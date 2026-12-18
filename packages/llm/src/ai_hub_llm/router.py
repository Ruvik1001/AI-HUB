from __future__ import annotations

import asyncio
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import Enum

import httpx
from ai_hub_core.config import BudgetConfig, Settings
from ai_hub_core.models import UsageRecord
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession


class ModelTier(str, Enum):
    NANO = "nano"
    CHEAP = "cheap"
    STANDARD = "standard"
    STRONG = "strong"
    EMBED = "embed"


# Logical names (LiteLLM) + direct OpenAI-compatible model ids
TIER_MODELS: dict[ModelTier, str] = {
    ModelTier.NANO: "hub/nano",
    ModelTier.CHEAP: "hub/cheap",
    ModelTier.STANDARD: "hub/standard",
    ModelTier.STRONG: "hub/strong",
    ModelTier.EMBED: "hub/embed",
}

# Cost-first defaults via RouterAI (override with ROUTERAI_MODEL_* / QCODE_MODEL_* env)
# Verified 2026-12 against live keys: Claude ids 404 on OpenAI-compat chat/completions.
ROUTERAI_TIER_MODELS: dict[ModelTier, str] = {
    ModelTier.NANO: "openai/gpt-4o-mini",
    ModelTier.CHEAP: "deepseek/deepseek-chat",
    ModelTier.STANDARD: "openai/gpt-4.1-mini",
    ModelTier.STRONG: "openai/gpt-4.1",
    ModelTier.EMBED: "openai/text-embedding-3-small",
}

# QCode OpenAI-compatible ids (Claude on QCode needs /api/v1/messages — not used here)
QCODE_TIER_MODELS: dict[ModelTier, str] = {
    ModelTier.NANO: "deepseek-v4.1-flash",
    ModelTier.CHEAP: "deepseek-v4.1-flash",
    ModelTier.STANDARD: "deepseek-v4.1-flash",
    ModelTier.STRONG: "deepseek-v4.1-flash",
    ModelTier.EMBED: "text-embedding-3-small",
}

# USD per 1M tokens (in, out) — approx public list prices for our defaults
TIER_COST: dict[ModelTier, tuple[float, float]] = {
    ModelTier.NANO: (0.15, 0.60),  # gpt-4o-mini-ish
    ModelTier.CHEAP: (0.14, 0.28),  # deepseek-chat-ish
    ModelTier.STANDARD: (0.40, 1.60),  # gpt-4.1-mini-ish
    ModelTier.STRONG: (2.00, 8.00),  # gpt-4.1
    ModelTier.EMBED: (0.02, 0.02),
}

MODE_DEFAULT_TIER: dict[str, ModelTier] = {
    "ask": ModelTier.NANO,
    "plan": ModelTier.CHEAP,
    "agent": ModelTier.STANDARD,
    "debug": ModelTier.CHEAP,
    "multitask": ModelTier.STANDARD,
}


@dataclass
class ChatResult:
    content: str
    model: str
    tier: ModelTier
    prompt_tokens: int
    completion_tokens: int
    cost_usd: float
    mocked: bool = False
    provider: str = "mock"
    pending_approvals: list[dict] | None = None
    thinking_level: str = "auto"
    # Visible agent traces for UI (VS Code / Web / TG)
    tool_trace: list[dict] | None = None
    reasoning: str | None = None
    routing: dict | None = None
    usage_missing: bool = False
    error_class: str | None = None


class BudgetExceeded(Exception):
    def __init__(self, message: str, spent: float, limit: float):
        super().__init__(message)
        self.spent = spent
        self.limit = limit


class RequestAborted(Exception):
    """Raised when an in-flight chat is aborted by Hub control."""


class UsageLedger:
    def __init__(self, session: AsyncSession, hub_id: str):
        self.session = session
        self.hub_id = hub_id

    async def record(
        self,
        *,
        user_id: uuid.UUID,
        model: str,
        tier: str,
        session_mode: str,
        prompt_tokens: int,
        completion_tokens: int,
        cost_usd: float,
        conversation_id: uuid.UUID | None = None,
        agent_id: str | None = None,
    ) -> UsageRecord:
        row = UsageRecord(
            hub_id=self.hub_id,
            user_id=user_id,
            conversation_id=conversation_id,
            model=model,
            tier=tier,
            session_mode=session_mode,
            agent_id=agent_id,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            cost_usd=cost_usd,
        )
        self.session.add(row)
        await self.session.flush()
        try:
            from ai_hub_core.observability.cost import CostEvent, record_cost

            provider = (tier or "unknown")[:64]
            if model and "/" in model:
                provider = model.split("/", 1)[0][:64]
            record_cost(
                CostEvent(
                    provider=provider,
                    tokens_in=int(prompt_tokens or 0),
                    tokens_out=int(completion_tokens or 0),
                    cost_usd=float(cost_usd) if cost_usd is not None else None,
                    model=model,
                    agent_id=agent_id,
                )
            )
        except Exception:  # noqa: BLE001
            pass
        return row

    async def user_spend_since(self, user_id: uuid.UUID, since: datetime) -> float:
        q = await self.session.execute(
            select(func.coalesce(func.sum(UsageRecord.cost_usd), 0.0)).where(
                UsageRecord.hub_id == self.hub_id,
                UsageRecord.user_id == user_id,
                UsageRecord.created_at >= since,
            )
        )
        return float(q.scalar_one())

    async def hub_spend_since(self, since: datetime) -> float:
        q = await self.session.execute(
            select(func.coalesce(func.sum(UsageRecord.cost_usd), 0.0)).where(
                UsageRecord.hub_id == self.hub_id,
                UsageRecord.created_at >= since,
            )
        )
        return float(q.scalar_one())


class BudgetGuard:
    def __init__(self, ledger: UsageLedger, budgets: BudgetConfig):
        self.ledger = ledger
        self.budgets = budgets

    async def check(
        self,
        user_id: uuid.UUID,
        *,
        pending_usd: float = 0.0,
        project_id: uuid.UUID | None = None,
    ) -> None:
        from ai_hub_llm.reservation import reserved_total

        now = datetime.now(UTC)
        day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        daily = await self.ledger.user_spend_since(user_id, day_start)
        monthly = await self.ledger.user_spend_since(user_id, month_start)
        hub_monthly = await self.ledger.hub_spend_since(month_start)
        reserved_user = reserved_total(hub_id=self.ledger.hub_id, user_id=str(user_id))
        reserved_hub = reserved_total(hub_id=self.ledger.hub_id)
        pending = max(0.0, float(pending_usd))
        if daily + reserved_user + pending >= self.budgets.daily_usd:
            raise BudgetExceeded(
                "Daily user budget exceeded",
                daily + reserved_user + pending,
                self.budgets.daily_usd,
            )
        if monthly + reserved_user + pending >= self.budgets.monthly_usd:
            raise BudgetExceeded(
                "Monthly user budget exceeded",
                monthly + reserved_user + pending,
                self.budgets.monthly_usd,
            )
        if hub_monthly + reserved_hub + pending >= self.budgets.hub_monthly_usd:
            raise BudgetExceeded(
                "Hub monthly budget exceeded",
                hub_monthly + reserved_hub + pending,
                self.budgets.hub_monthly_usd,
            )
        proj_limit = getattr(self.budgets, "project_monthly_usd", None)
        if project_id is not None and proj_limit is not None:
            reserved_proj = reserved_total(
                hub_id=self.ledger.hub_id, project_id=str(project_id)
            )
            # Project spend tracked via reservations only until usage_records.project_id ships
            if reserved_proj + pending >= float(proj_limit):
                raise BudgetExceeded(
                    "Project monthly budget exceeded",
                    reserved_proj + pending,
                    float(proj_limit),
                )

    async def reserve_for_request(
        self,
        user_id: uuid.UUID,
        *,
        estimate_usd: float,
        project_id: uuid.UUID | None = None,
    ):
        """Hard-stop check including in-flight reservations, then reserve estimate."""
        from ai_hub_llm.reservation import active_count, reserve

        max_c = int(getattr(self.budgets, "max_concurrent_per_user", 4) or 4)
        if max_c > 0 and active_count(hub_id=self.ledger.hub_id, user_id=str(user_id)) >= max_c:
            raise BudgetExceeded(
                "Max concurrent requests for user exceeded",
                float(active_count(hub_id=self.ledger.hub_id, user_id=str(user_id))),
                float(max_c),
            )
        await self.check(user_id, pending_usd=estimate_usd, project_id=project_id)
        return reserve(
            hub_id=self.ledger.hub_id,
            user_id=str(user_id),
            amount_usd=estimate_usd,
            project_id=str(project_id) if project_id else None,
        )

    async def usage_summary(self, user_id: uuid.UUID) -> dict:
        from ai_hub_llm.reservation import reserved_total

        now = datetime.now(UTC)
        day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        daily = await self.ledger.user_spend_since(user_id, day_start)
        monthly = await self.ledger.user_spend_since(user_id, month_start)
        hub_monthly = await self.ledger.hub_spend_since(month_start)
        soft = float(self.budgets.soft_alert_pct)
        hard = float(self.budgets.hard_alert_pct)
        alerts: list[str] = []
        if self.budgets.daily_usd > 0 and daily / self.budgets.daily_usd >= hard:
            alerts.append("daily_hard")
        elif self.budgets.daily_usd > 0 and daily / self.budgets.daily_usd >= soft:
            alerts.append("daily_soft")
        if self.budgets.monthly_usd > 0 and monthly / self.budgets.monthly_usd >= hard:
            alerts.append("monthly_hard")
        elif self.budgets.monthly_usd > 0 and monthly / self.budgets.monthly_usd >= soft:
            alerts.append("monthly_soft")
        return {
            "daily_spend": daily,
            "monthly_spend": monthly,
            "hub_monthly_spend": hub_monthly,
            "reserved_usd": reserved_total(hub_id=self.ledger.hub_id, user_id=str(user_id)),
            "limits": self.budgets.model_dump(),
            "alerts": alerts,
            "window_days": (now - (now - timedelta(days=30))).days,
        }


async def fetch_provider_balances(settings: Settings) -> dict:
    """Best-effort balance probes for RouterAI (+ QCode stub)."""
    out: dict = {"routerai": None, "qcode": None}
    if settings.routerai_api_key:
        try:
            async with httpx.AsyncClient(timeout=20.0) as client:
                resp = await client.get(
                    f"{settings.routerai_base_url.rstrip('/')}/credits",
                    headers={"Authorization": f"Bearer {settings.routerai_api_key}"},
                )
                if resp.status_code < 400:
                    out["routerai"] = resp.json()
                else:
                    out["routerai"] = {"error": resp.status_code, "body": resp.text[:300]}
        except Exception as exc:  # noqa: BLE001
            out["routerai"] = {"error": str(exc)}
    if settings.qcode_api_key:
        # QCode does not publish a stable public credits endpoint; report configured.
        out["qcode"] = {
            "configured": True,
            "note": "Check balance in https://qcode.cc dashboard; remaining ~configured by you",
            "base_url": settings.qcode_base_url,
        }
    return out


class ModelRouter:
    def __init__(self, settings: Settings, mock: bool = False):
        self.settings = settings
        self.mock = mock or settings.llm_mock
        self.cost_optimizer = None  # lazily CostOptimizer; optional analytics sink
        self._last_fallback_trace: dict | None = None

    def get_cost_optimizer(self):
        if self.cost_optimizer is None:
            from ai_hub_llm.cost_optimizer import CostOptimizer

            self.cost_optimizer = CostOptimizer()
        return self.cost_optimizer

    def resolve_tier(self, session_mode: str, requested: str | None = None, boost: bool = False) -> ModelTier:
        if requested:
            return ModelTier(requested)
        tier = MODE_DEFAULT_TIER.get(session_mode, ModelTier.CHEAP)
        if boost and tier != ModelTier.STRONG:
            order = [ModelTier.NANO, ModelTier.CHEAP, ModelTier.STANDARD, ModelTier.STRONG]
            idx = order.index(tier)
            return order[min(idx + 1, len(order) - 1)]
        return tier

    def estimate_cost(self, tier: ModelTier, prompt_tokens: int, completion_tokens: int) -> float:
        pin, pout = TIER_COST[tier]
        return (prompt_tokens * pin + completion_tokens * pout) / 1_000_000

    def _cost_from_usage(
        self, tier: ModelTier, usage: dict, prompt_tokens: int, completion_tokens: int
    ) -> float:
        """Prefer our token estimate. Provider `cost` is often wrong/opaque (RouterAI)."""
        estimated = self.estimate_cost(tier, prompt_tokens, completion_tokens)
        raw = usage.get("cost")
        if raw is None:
            raw = (usage.get("total_cost") or usage.get("cost_usd"))
        if raw is None:
            return estimated
        try:
            provider_cost = float(raw)
        except (TypeError, ValueError):
            return estimated
        if provider_cost < 0:
            return estimated
        # Reject absurd provider numbers (e.g. $1.40 for ~4k tokens on gpt-4.1)
        if estimated <= 0:
            return provider_cost if provider_cost < 1.0 else 0.0
        ratio = provider_cost / estimated
        if ratio > 5.0 or ratio < 0.05:
            return estimated
        return provider_cost

    def _model_for(self, provider: str, tier: ModelTier, *, operator_mode: bool = False) -> str:
        import os

        if provider == "routerai":
            if operator_mode:
                # OpenAI tiers moralize / invent «platform rules»; Operator is a private owner channel.
                op = os.getenv("ROUTERAI_MODEL_OPERATOR") or os.getenv(
                    f"ROUTERAI_MODEL_OPERATOR_{tier.value.upper()}"
                )
                if op:
                    return op
                return "deepseek/deepseek-chat"
            env = os.getenv(f"ROUTERAI_MODEL_{tier.value.upper()}")
            return env or ROUTERAI_TIER_MODELS[tier]
        if provider == "qcode":
            env = os.getenv(f"QCODE_MODEL_{tier.value.upper()}")
            return env or QCODE_TIER_MODELS[tier]
        return TIER_MODELS[tier]

    def _provider_chain(
        self,
        tier: ModelTier,
        *,
        operator_mode: bool = False,
        required_capabilities: list[str] | None = None,
    ) -> list[tuple[str, str, str]]:
        """Return list of (provider, base_url, model_id) — SSRF-checked, circuit-aware."""
        import os

        from ai_hub_llm.providers import circuit_allow, get_spec
        from ai_hub_llm.safety import validate_provider_base_url

        chain: list[tuple[str, str, str]] = []
        rejected: list[dict[str, str]] = []

        def _try_add(provider: str, base_url: str, model: str, *, local: bool = False) -> None:
            if not circuit_allow(provider):
                rejected.append({"provider": provider, "reason": "circuit_open"})
                return
            ok, err = validate_provider_base_url(
                base_url, allow_http_local=local, allow_loopback=local
            )
            if not ok:
                rejected.append({"provider": provider, "reason": err or "bad_base_url"})
                return
            spec = get_spec(provider)
            if spec and required_capabilities:
                from ai_hub_llm.providers import capabilities_for

                caps = capabilities_for(spec)
                ok_caps, missing = caps.supports(required_capabilities)
                if not ok_caps:
                    rejected.append(
                        {
                            "provider": provider,
                            "reason": f"missing_capabilities:{','.join(missing)}",
                        }
                    )
                    return
            chain.append((provider, base_url.rstrip("/"), model))

        # RouterAI first; QCode coding fallback; optional OpenRouter; LiteLLM last
        if self.settings.routerai_api_key:
            _try_add(
                "routerai",
                self.settings.routerai_base_url,
                self._model_for("routerai", tier, operator_mode=operator_mode),
            )
        if self.settings.qcode_api_key:
            _try_add(
                "qcode",
                self.settings.qcode_base_url,
                self._model_for("qcode", tier, operator_mode=operator_mode),
            )
        or_key = (os.getenv("OPENROUTER_API_KEY") or "").strip()
        if or_key:
            or_base = (os.getenv("OPENROUTER_BASE_URL") or "https://openrouter.ai/api/v1").strip()
            _try_add("openrouter", or_base, self._model_for("routerai", tier, operator_mode=operator_mode))
        if self.settings.litellm_api_key and self.settings.litellm_base_url:
            _try_add(
                "litellm",
                f"{self.settings.litellm_base_url.rstrip('/')}/v1",
                TIER_MODELS[tier],
                local=True,
            )
        # Local OpenAI-compat (opt-in via base URL env; no silent cloud fallback when prefer_local)
        ollama_base = (os.getenv("OLLAMA_BASE_URL") or "").strip()
        if ollama_base:
            ollama_model = (os.getenv("OLLAMA_MODEL") or TIER_MODELS[tier]).strip()
            _try_add("ollama", ollama_base, ollama_model, local=True)
        vllm_base = (os.getenv("VLLM_BASE_URL") or "").strip()
        if vllm_base:
            vllm_model = (os.getenv("VLLM_MODEL") or TIER_MODELS[tier]).strip()
            _try_add("vllm", vllm_base, vllm_model, local=True)
        self._last_rejected = rejected
        return chain

    def plan_routing(
        self,
        *,
        session_mode: str = "ask",
        tier: str | None = None,
        boost: bool = False,
        required_capabilities: list[str] | None = None,
        estimated_prompt_tokens: int = 500,
        estimated_completion_tokens: int = 500,
        operator_mode: bool = False,
        budget_remaining_usd: float | None = None,
        prefer_local: bool = False,
    ) -> dict:
        """Inspectable routing decision (no network)."""
        from ai_hub_llm.contracts import RoutingDecision
        from ai_hub_llm.providers import executor_for_provider, get_spec

        resolved = self.resolve_tier(session_mode, tier, boost=boost)
        req = list(required_capabilities or [])
        if prefer_local and "privacy_local" not in req:
            req.append("privacy_local")
        chain = self._provider_chain(
            resolved, operator_mode=operator_mode, required_capabilities=req or None
        )
        # Filter privacy: do not silently fall back from local-only to cloud
        if prefer_local:
            local_chain = []
            for p, u, m in chain:
                spec = get_spec(p)
                if spec and spec.privacy_local:
                    local_chain.append((p, u, m))
            if not local_chain and chain:
                return RoutingDecision(
                    selected_provider="",
                    selected_model="",
                    tier=resolved.value,
                    reason="privacy_policy_blocks_cloud_fallback",
                    required_capabilities=req,
                    estimated_cost_usd=self.estimate_cost(
                        resolved, estimated_prompt_tokens, estimated_completion_tokens
                    ),
                    budget_remaining_usd=budget_remaining_usd,
                    fallback_chain=[],
                    privacy_policy="local",
                    data_residency_note="prefer_local_set_no_local_provider",
                    rejected_candidates=list(getattr(self, "_last_rejected", []) or [])
                    + [{"provider": p, "reason": "cloud_blocked_by_privacy"} for p, _, _ in chain],
                    executor="",
                ).to_dict()
            chain = local_chain or chain

        est = self.estimate_cost(resolved, estimated_prompt_tokens, estimated_completion_tokens)
        if not chain:
            sel = "mock" if self.mock else ""
            return RoutingDecision(
                selected_provider=sel,
                selected_model=TIER_MODELS[resolved],
                tier=resolved.value,
                reason="no_configured_provider" if not self.mock else "llm_mock",
                required_capabilities=req,
                estimated_cost_usd=est,
                budget_remaining_usd=budget_remaining_usd,
                fallback_chain=[],
                privacy_policy="local" if prefer_local else "cloud",
                rejected_candidates=list(getattr(self, "_last_rejected", []) or []),
                executor=executor_for_provider(sel) if sel else "",
            ).to_dict()

        provider, _base, model = chain[0]
        reason = f"tier={resolved.value};mode={session_mode};cost_first_chain"
        if boost:
            reason += ";boost"
        return RoutingDecision(
            selected_provider=provider,
            selected_model=model,
            tier=resolved.value,
            reason=reason,
            required_capabilities=req,
            estimated_cost_usd=est,
            budget_remaining_usd=budget_remaining_usd,
            fallback_chain=[f"{p}:{m}" for p, _, m in chain],
            privacy_policy="local" if prefer_local else "cloud",
            rejected_candidates=list(getattr(self, "_last_rejected", []) or []),
            executor=executor_for_provider(provider),
        ).to_dict()

    def _api_key_for(self, provider: str) -> str:
        import os

        if provider == "routerai":
            return self.settings.routerai_api_key
        if provider == "qcode":
            return self.settings.qcode_api_key
        if provider == "openrouter":
            return (os.getenv("OPENROUTER_API_KEY") or "").strip()
        if provider == "ollama":
            return (os.getenv("OLLAMA_API_KEY") or "ollama").strip()
        if provider == "vllm":
            return (os.getenv("VLLM_API_KEY") or "vllm").strip()
        return self.settings.litellm_api_key

    async def chat(
        self,
        *,
        messages: list[dict],
        session_mode: str = "ask",
        tier: str | None = None,
        boost: bool = False,
        system_extra: str | None = None,
        tools: list[dict] | None = None,
        tool_executor=None,
        max_tool_rounds: int = 4,
        abort_check=None,
        thinking_level: str = "auto",
        request_timeout: float = 120.0,
        operator_mode: bool = False,
        required_capabilities: list[str] | None = None,
        prefer_local: bool = False,
        max_output_tokens: int | None = None,
        privacy_policy: str | None = None,
        allow_cloud_fallback: bool = False,
        data_classification: str | None = None,
        side_effect_guard=None,
        idempotency_scope: str = "",
        validate_json_schema: dict | None = None,
    ) -> ChatResult:
        import json

        from ai_hub_llm.contracts import classify_provider_error, is_retryable
        from ai_hub_llm.fallback import (
            FallbackOrchestrator,
            FallbackReason,
            map_error_to_fallback_reason,
        )
        from ai_hub_llm.privacy_policies import (
            InferencePrivacyPolicy,
            cloud_inference_allowed,
            resolve_privacy_policy,
        )
        from ai_hub_llm.providers import circuit_failure, circuit_success, executor_for_provider
        from ai_hub_llm.safety import redact_secrets
        from ai_hub_llm.side_effects import SideEffectGuard

        def _check_abort() -> None:
            if abort_check and abort_check():
                raise RequestAborted("Request aborted by operator")

        resolved = self.resolve_tier(session_mode, tier, boost=boost)
        think = (thinking_level or "auto").lower()
        full_messages = list(messages)
        if system_extra:
            full_messages = [{"role": "system", "content": system_extra}, *full_messages]

        # Resolve Stage-7 privacy (backward compat: prefer_local ≈ local_preferred/local_only)
        pol = privacy_policy
        if pol is None and prefer_local:
            pol = InferencePrivacyPolicy.LOCAL_ONLY.value
        elif pol is None:
            pol = InferencePrivacyPolicy.CLOUD_PREFERRED.value
        from ai_hub_llm.inference.task_requirements import PrivacyClass

        klass = PrivacyClass(data_classification) if data_classification else PrivacyClass.INTERNAL
        privacy_ctx = resolve_privacy_policy(
            requested=pol,
            data_classification=klass,
            allow_cloud_fallback=allow_cloud_fallback,
        )
        prefer_local = prefer_local or (
            privacy_ctx.policy
            in {
                InferencePrivacyPolicy.LOCAL_ONLY,
                InferencePrivacyPolicy.LOCAL_PREFERRED,
            }
        )

        guard = side_effect_guard or SideEffectGuard(scope=idempotency_scope or str(uuid.uuid4()))
        if tools and tool_executor and not getattr(tool_executor, "__aihub_side_effect_guard__", False):
            tool_executor = guard.wrap_tool_executor(tool_executor)

        req_caps = list(required_capabilities or [])
        if tools:
            req_caps.append("tools")
        # prefer_local for plan_routing: hard-block cloud when policy forbids it
        plan_prefer_local = privacy_ctx.policy == InferencePrivacyPolicy.LOCAL_ONLY or (
            privacy_ctx.policy == InferencePrivacyPolicy.LOCAL_PREFERRED
            and not cloud_inference_allowed(privacy_ctx)
        )
        routing = self.plan_routing(
            session_mode=session_mode,
            tier=tier,
            boost=boost,
            required_capabilities=req_caps or None,
            operator_mode=operator_mode,
            prefer_local=plan_prefer_local,
        )
        routing["privacy_policy"] = privacy_ctx.policy.value
        chain = self._provider_chain(
            resolved,
            operator_mode=operator_mode,
            required_capabilities=req_caps or None,
        )
        if privacy_ctx.policy == InferencePrivacyPolicy.LOCAL_ONLY or (
            prefer_local and not cloud_inference_allowed(privacy_ctx)
        ):
            from ai_hub_llm.providers import get_spec

            chain = [
                (p, u, m)
                for p, u, m in chain
                if (get_spec(p) and get_spec(p).privacy_local)
            ]
        elif privacy_ctx.policy == InferencePrivacyPolicy.LOCAL_PREFERRED and not cloud_inference_allowed(
            privacy_ctx
        ):
            from ai_hub_llm.providers import get_spec

            local_only_chain = [
                (p, u, m)
                for p, u, m in chain
                if (get_spec(p) and get_spec(p).privacy_local)
            ]
            chain = local_only_chain
        if self.mock or not chain:
            _check_abort()
            # Optional mock tool loop for CI: message contains [[tool:name|{json}]]
            mock_trace: list[dict] = []
            if tools and tool_executor:
                import json as _json
                import re as _re

                last_user = next(
                    (m.get("content") for m in reversed(full_messages) if m.get("role") == "user"),
                    "",
                )
                text = last_user if isinstance(last_user, str) else str(last_user)
                m = _re.search(r"\[\[tool:([a-zA-Z0-9_.-]+)\|(\{.*?\})\]\]", text, _re.DOTALL)
                if m:
                    tname, targs_raw = m.group(1), m.group(2)
                    try:
                        targs = _json.loads(targs_raw)
                    except _json.JSONDecodeError:
                        targs = {}
                    if asyncio.iscoroutinefunction(tool_executor):
                        tres = await tool_executor(tname, targs if isinstance(targs, dict) else {})
                    else:
                        tres = await asyncio.to_thread(
                            tool_executor, tname, targs if isinstance(targs, dict) else {}
                        )
                    mock_trace.append({"tool": tname, "ok": bool((tres or {}).get("ok", True)), "args": tname})
                    reply = (
                        f"[mock:{resolved.value}/{session_mode}] tool={tname} "
                        f"result={_json.dumps(tres, ensure_ascii=False, default=str)[:2000]}"
                    )
                    pt, ct = max(len(str(full_messages)) // 4, 1), max(len(reply) // 4, 1)
                    return ChatResult(
                        content=reply,
                        model=TIER_MODELS[resolved],
                        tier=resolved,
                        prompt_tokens=pt,
                        completion_tokens=ct,
                        cost_usd=self.estimate_cost(resolved, pt, ct),
                        mocked=True,
                        provider="mock",
                        thinking_level=think,
                        tool_trace=mock_trace,
                        routing=routing,
                        usage_missing=True,
                    )
            reply = self._mock_reply(full_messages, resolved, session_mode)
            pt, ct = max(len(str(full_messages)) // 4, 1), max(len(reply) // 4, 1)
            return ChatResult(
                content=reply,
                model=TIER_MODELS[resolved],
                tier=resolved,
                prompt_tokens=pt,
                completion_tokens=ct,
                cost_usd=self.estimate_cost(resolved, pt, ct),
                mocked=True,
                provider="mock",
                thinking_level=think,
                routing=routing,
                usage_missing=True,
            )

        last_error: Exception | None = None
        total_pt = total_ct = 0
        total_cost = 0.0
        pending_approvals: list[dict] = []
        tool_trace: list[dict] = []
        reasoning_chunks: list[str] = []
        fb_chain = [
            (p, m, executor_for_provider(p)) for p, _u, m in chain
        ]
        fallback_orch = FallbackOrchestrator(fb_chain, max_attempts=min(4, max(1, len(fb_chain) or 1)))
        self._last_fallback_trace = None

        def _collect_approval(result: dict) -> None:
            if result.get("needs_approval") and result.get("approval_id"):
                pending_approvals.append(
                    {
                        "approval_id": result["approval_id"],
                        "host": result.get("host"),
                        "command": result.get("command"),
                        "tool": "ssh_run",
                    }
                )

        def _clip(val: object, n: int = 400) -> str:
            s = val if isinstance(val, str) else json.dumps(val, ensure_ascii=False, default=str)
            s = s.replace("\n", " ").strip()
            return s if len(s) <= n else s[: n - 1] + "…"

        def _capture_reasoning(msg: dict) -> None:
            for key in ("reasoning_content", "reasoning", "thinking"):
                raw = msg.get(key)
                if isinstance(raw, str) and raw.strip():
                    reasoning_chunks.append(raw.strip())
                    return
            # Some providers nest reasoning under message.reasoning.summary
            nested = msg.get("reasoning")
            if isinstance(nested, dict):
                for key in ("content", "summary", "text"):
                    raw = nested.get(key)
                    if isinstance(raw, str) and raw.strip():
                        reasoning_chunks.append(raw.strip())
                        return

        usage_missing = False

        def _finish(content: str, *, provider: str, model: str) -> ChatResult:
            return ChatResult(
                content=content,
                model=f"{provider}:{model}",
                tier=resolved,
                prompt_tokens=total_pt,
                completion_tokens=total_ct,
                cost_usd=total_cost,
                mocked=False,
                provider=provider,
                pending_approvals=pending_approvals or None,
                thinking_level=think,
                tool_trace=tool_trace or None,
                reasoning="\n\n".join(reasoning_chunks)[:12000] if reasoning_chunks else None,
                routing={**routing, "selected_provider": provider, "selected_model": model},
                usage_missing=usage_missing,
            )

        async def _post_completion(client: httpx.AsyncClient, provider: str, url: str, payload: dict):
            """POST with one retry on safe transient errors only."""
            last: Exception | None = None
            for attempt in range(2):
                try:
                    resp = await client.post(
                        url,
                        headers={"Authorization": f"Bearer {self._api_key_for(provider)}"},
                        json=payload,
                    )
                    if resp.status_code in {429, 502, 503, 504} and attempt == 0:
                        await asyncio.sleep(0.4 * (attempt + 1))
                        continue
                    return resp
                except (httpx.TimeoutException, httpx.TransportError) as exc:
                    last = exc
                    if attempt == 0 and is_retryable(classify_provider_error(exc)):
                        await asyncio.sleep(0.4)
                        continue
                    raise
            if last:
                raise last
            raise RuntimeError("provider_post_failed")

        # Map provider -> base_url for orchestrated fallback walks
        base_by_provider_model = {(p, m): u for p, u, m in chain}

        while True:
            cand = fallback_orch.next_candidate()
            if cand is None:
                break
            provider, model, _exec = cand
            base_url = base_by_provider_model.get((provider, model))
            if not base_url:
                continue
            guard.begin_inference_attempt()
            try:
                working = list(full_messages)
                timeout = max(30.0, float(request_timeout or 120.0))
                async with httpx.AsyncClient(timeout=timeout) as client:
                    for _round in range(max_tool_rounds if tools and tool_executor else 1):
                        _check_abort()
                        payload: dict = {"model": model, "messages": working}
                        if max_output_tokens:
                            payload["max_tokens"] = int(max_output_tokens)
                        if tools and tool_executor:
                            payload["tools"] = tools
                            payload["tool_choice"] = "auto"
                        # Soft routing hints (ignored by providers that don't support them)
                        if think == "minimal":
                            payload["service_tier"] = "flex"
                        elif think == "high":
                            payload["service_tier"] = "priority"
                        if think in {"medium", "high"} and "gpt" not in model.lower():
                            # Best-effort for reasoning-capable ids; retried without on 400
                            payload["reasoning_effort"] = "high" if think == "high" else "medium"
                        url = f"{base_url.rstrip('/')}/chat/completions"
                        resp = await _post_completion(client, provider, url, payload)
                        if resp.status_code == 400 and (
                            "reasoning_effort" in payload or "service_tier" in payload
                        ):
                            payload.pop("reasoning_effort", None)
                            payload.pop("service_tier", None)
                            resp = await _post_completion(client, provider, url, payload)
                        _check_abort()
                        if resp.status_code >= 400:
                            raise httpx.HTTPStatusError(
                                f"HTTP {resp.status_code}: {redact_secrets(resp.text[:200])}",
                                request=resp.request,
                                response=resp,
                            )
                        data = resp.json()
                        msg = (data.get("choices") or [{}])[0].get("message") or {}
                        if not msg and data.get("error"):
                            raise RuntimeError(redact_secrets(str(data.get("error"))[:300]))
                        # Refusal / empty
                        if msg.get("refusal"):
                            circuit_success(provider)
                            return _finish(
                                f"[refusal] {msg.get('refusal')}",
                                provider=provider,
                                model=model,
                            )
                        _capture_reasoning(msg)
                        usage = data.get("usage")
                        if not usage:
                            usage_missing = True
                            usage = {}
                        step_pt = int(usage.get("prompt_tokens") or 0)
                        step_ct = int(usage.get("completion_tokens") or 0)
                        if step_pt == 0 and step_ct == 0:
                            usage_missing = True
                            step_pt = max(len(str(working)) // 4, 1)
                            step_ct = max(len(str(msg.get("content") or "")) // 4, 1)
                        total_pt += step_pt
                        total_ct += step_ct
                        total_cost += self._cost_from_usage(resolved, usage, step_pt, step_ct)
                        tool_calls = list(msg.get("tool_calls") or [])
                        # Recover DSML / XML tool markup when provider put it in content
                        if not tool_calls and tool_executor and msg.get("content"):
                            try:
                                from ai_hub_core.tool_markup import extract_tool_calls_from_content

                                tool_calls = extract_tool_calls_from_content(msg.get("content"))
                            except Exception:  # noqa: BLE001
                                tool_calls = []
                        if not tool_calls or not tool_executor:
                            content = msg.get("content") or ""
                            if not content.strip() and not pending_approvals:
                                content = "[empty_response] Provider returned no content."
                            # Never dump raw DSML / <tool_call> into the user chat
                            try:
                                from ai_hub_core.tool_markup import (
                                    looks_like_tool_markup,
                                    strip_tool_markup,
                                )

                                if looks_like_tool_markup(content):
                                    cleaned = strip_tool_markup(content)
                                    content = cleaned or (
                                        "Модель попыталась вызвать инструмент, но вызов "
                                        "не удалось разобрать. Повтори запрос или смени mode на Agent."
                                    )
                                else:
                                    content = strip_tool_markup(content) or content
                            except Exception:  # noqa: BLE001
                                pass
                            if validate_json_schema:
                                try:
                                    mjson = json.loads(content)
                                    for k in validate_json_schema.get("required") or []:
                                        if k not in mjson:
                                            raise ValueError(f"missing:{k}")
                                except Exception as schema_exc:  # noqa: BLE001
                                    fallback_orch.record(
                                        provider=provider,
                                        model=model,
                                        executor=executor_for_provider(provider),
                                        reason=FallbackReason.INVALID_JSON_SCHEMA,
                                        error_class="invalid_json_schema",
                                        ok=False,
                                    )
                                    raise RuntimeError(
                                        f"invalid_json_schema:{schema_exc}"
                                    ) from schema_exc
                            if pending_approvals:
                                lines = [
                                    content.strip() or "Нужно ваше одобрение на опасные действия:",
                                    "",
                                ]
                                for p in pending_approvals:
                                    lines.append(
                                        f"⚠️ `{p.get('host')}`:\n```\n{p.get('command')}\n```"
                                    )
                                content = "\n".join(lines)
                            circuit_success(provider)
                            fallback_orch.record(
                                provider=provider,
                                model=model,
                                executor=executor_for_provider(provider),
                                reason=FallbackReason.SUCCESS,
                                ok=True,
                            )
                            self._last_fallback_trace = fallback_orch.trace.to_dict()
                            result = _finish(content, provider=provider, model=model)
                            if result.routing is not None:
                                result.routing = {
                                    **(result.routing if isinstance(result.routing, dict) else {}),
                                    "fallback_trace": self._last_fallback_trace,
                                    "privacy_policy": privacy_ctx.policy.value,
                                }
                            _ex = executor_for_provider(provider)
                            _fb = len(fallback_orch.trace.hops) > 1
                            self.get_cost_optimizer().record(
                                estimated_cost_usd=result.cost_usd,
                                confirmed_cost_usd=None if result.usage_missing else result.cost_usd,
                                usage_missing=result.usage_missing,
                                prompt_tokens=result.prompt_tokens,
                                completion_tokens=result.completion_tokens,
                                model=result.model,
                                provider=result.provider,
                                executor=_ex,
                                fallback_used=_fb,
                            )
                            try:
                                from ai_hub_core.observability.metrics import record_inference

                                record_inference(
                                    executor=_ex,
                                    outcome="success",
                                    fallback_used=_fb,
                                    provider=provider,
                                )
                            except Exception:  # noqa: BLE001 — metrics must not break chat
                                pass
                            return result
                        working.append(
                            {
                                "role": "assistant",
                                "content": msg.get("content"),
                                "tool_calls": tool_calls,
                            }
                        )
                        stopped_for_approval = False
                        _READONLY_TOOLS = frozenset(
                            {
                                "local_read",
                                "local_list",
                                "local_grep",
                                "local_glob",
                                "local_tree",
                                "web_fetch",
                                "hub_file_read",
                                "skills_list",
                                "media_search",
                            }
                        )

                        def _parse_tc(tc: dict) -> tuple[str, dict, str]:
                            fn = tc.get("function") or {}
                            name = fn.get("name") or ""
                            raw_args = fn.get("arguments") or "{}"
                            try:
                                args = json.loads(raw_args) if isinstance(raw_args, str) else raw_args
                            except json.JSONDecodeError:
                                args = {}
                            if not isinstance(args, dict):
                                args = {}
                            return name, args, str(tc.get("id") or name)

                        parsed = [_parse_tc(tc) for tc in tool_calls]
                        # Batch consecutive read-only tools in parallel; serialize writes/runs.
                        batches: list[list[tuple[str, dict, str]]] = []
                        for item in parsed:
                            name, _args, _tid = item
                            if name in _READONLY_TOOLS and batches and all(
                                n in _READONLY_TOOLS for n, _, _ in batches[-1]
                            ):
                                batches[-1].append(item)
                            else:
                                batches.append([item])

                        async def _run_one(name: str, args: dict):
                            if asyncio.iscoroutinefunction(tool_executor):
                                return await tool_executor(name, args)
                            return await asyncio.to_thread(tool_executor, name, args)

                        for batch in batches:
                            _check_abort()
                            if len(batch) == 1:
                                name, args, tid = batch[0]
                                result = await _run_one(name, args)
                                results = [(name, args, tid, result)]
                            else:
                                gathered = await asyncio.gather(
                                    *[_run_one(name, args) for name, args, _tid in batch]
                                )
                                results = [
                                    (name, args, tid, result)
                                    for (name, args, tid), result in zip(batch, gathered)
                                ]
                            for name, args, tid, result in results:
                                ok = True
                                if isinstance(result, dict):
                                    _collect_approval(result)
                                    if result.get("needs_approval"):
                                        stopped_for_approval = True
                                    if result.get("ok") is False or result.get("error"):
                                        ok = False
                                tool_trace.append(
                                    {
                                        "tool": name,
                                        "ok": ok,
                                        "args": _clip(args, 280),
                                        "result": _clip(result, 500),
                                    }
                                )
                                working.append(
                                    {
                                        "role": "tool",
                                        "tool_call_id": tid,
                                        "content": json.dumps(result, ensure_ascii=False)[:8000],
                                    }
                                )
                            _check_abort()
                            if stopped_for_approval:
                                break
                        if stopped_for_approval:
                            # Don't let the model invent more destructive steps — return now.
                            lines = ["Нужно ваше одобрение, прежде чем выполнить:"]
                            for p in pending_approvals:
                                lines.append(
                                    f"\n⚠️ Хост `{p.get('host')}`:\n```\n{p.get('command')}\n```"
                                )
                            lines.append("\nНажмите «Одобрить» или «Отклонить» в Telegram.")
                            return _finish("\n".join(lines), provider=provider, model=model)
                    # exhausted rounds — ask once more without tools
                    resp = await client.post(
                        f"{base_url.rstrip('/')}/chat/completions",
                        headers={"Authorization": f"Bearer {self._api_key_for(provider)}"},
                        json={"model": model, "messages": working},
                    )
                    resp.raise_for_status()
                    data = resp.json()
                    msg = data["choices"][0]["message"]
                    _capture_reasoning(msg)
                    content = msg.get("content") or ""
                    try:
                        from ai_hub_core.tool_markup import strip_tool_markup

                        content = strip_tool_markup(content) or content
                    except Exception:  # noqa: BLE001
                        pass
                    circuit_success(provider)
                    return _finish(content, provider=provider, model=model)
            except Exception as exc:  # noqa: BLE001
                last_error = exc
                err_cls = classify_provider_error(exc)
                circuit_failure(provider, redact_secrets(str(exc)))
                reason = map_error_to_fallback_reason(err_cls, str(exc))
                fallback_orch.record(
                    provider=provider,
                    model=model,
                    executor=executor_for_provider(provider),
                    reason=reason,
                    error_class=err_cls,
                    ok=False,
                )
                # Do not fall back across privacy boundary when Local Only / no grant
                if privacy_ctx.policy == InferencePrivacyPolicy.LOCAL_ONLY or (
                    prefer_local and not cloud_inference_allowed(privacy_ctx)
                ):
                    break
                if err_cls == "cancelled":
                    raise
                continue

        self._last_fallback_trace = fallback_orch.trace.to_dict()
        err_cls = classify_provider_error(last_error) if last_error else "no_provider"
        if last_error:
            reply = (
                f"Не удалось вызвать LLM (tier={resolved.value}). "
                f"Проверьте model id / ключи RouterAI·QCode·OpenRouter.\n"
                f"error_class={err_cls}; last={redact_secrets(str(last_error))}"
            )
        else:
            reply = self._mock_reply(full_messages, resolved, session_mode)
            reply += "\n\n[provider-error] No LLM providers configured."
        pt, ct = max(len(str(full_messages)) // 4, 1), max(len(reply) // 4, 1)
        return ChatResult(
            content=reply,
            model=TIER_MODELS[resolved],
            tier=resolved,
            prompt_tokens=pt,
            completion_tokens=ct,
            cost_usd=self.estimate_cost(resolved, pt, ct),
            mocked=True,
            provider="mock",
            thinking_level=think,
            routing=routing,
            usage_missing=True,
            error_class=err_cls,
        )

    def _mock_reply(self, messages: list[dict], tier: ModelTier, mode: str) -> str:
        last = next((m["content"] for m in reversed(messages) if m.get("role") == "user"), "")
        return (
            f"[mock:{tier.value}/{mode}] I received your message "
            f"({len(last)} chars). Configure RouterAI/QCode for live models."
        )
