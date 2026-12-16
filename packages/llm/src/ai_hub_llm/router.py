from __future__ import annotations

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

# Cost-first defaults via RouterAI (override with env if needed)
ROUTERAI_TIER_MODELS: dict[ModelTier, str] = {
    ModelTier.NANO: "openai/gpt-4o-mini",
    ModelTier.CHEAP: "deepseek/deepseek-chat",
    ModelTier.STANDARD: "deepseek/deepseek-chat",
    ModelTier.STRONG: "anthropic/claude-sonnet-4",
    ModelTier.EMBED: "openai/text-embedding-3-small",
}

# QCode OpenAI-compatible ids for coding / strong work
QCODE_TIER_MODELS: dict[ModelTier, str] = {
    ModelTier.NANO: "deepseek-v4.1-flash",
    ModelTier.CHEAP: "deepseek-v4.1-flash",
    ModelTier.STANDARD: "deepseek-v4.1-flash",
    ModelTier.STRONG: "claude-sonnet-5-5",
    ModelTier.EMBED: "text-embedding-3-small",
}

TIER_COST: dict[ModelTier, tuple[float, float]] = {
    ModelTier.NANO: (0.05, 0.10),
    ModelTier.CHEAP: (0.15, 0.30),
    ModelTier.STANDARD: (0.40, 1.00),
    ModelTier.STRONG: (3.00, 15.00),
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


class BudgetExceeded(Exception):
    def __init__(self, message: str, spent: float, limit: float):
        super().__init__(message)
        self.spent = spent
        self.limit = limit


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

    async def check(self, user_id: uuid.UUID) -> None:
        now = datetime.now(UTC)
        day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        daily = await self.ledger.user_spend_since(user_id, day_start)
        monthly = await self.ledger.user_spend_since(user_id, month_start)
        hub_monthly = await self.ledger.hub_spend_since(month_start)
        if daily >= self.budgets.daily_usd:
            raise BudgetExceeded("Daily user budget exceeded", daily, self.budgets.daily_usd)
        if monthly >= self.budgets.monthly_usd:
            raise BudgetExceeded("Monthly user budget exceeded", monthly, self.budgets.monthly_usd)
        if hub_monthly >= self.budgets.hub_monthly_usd:
            raise BudgetExceeded("Hub monthly budget exceeded", hub_monthly, self.budgets.hub_monthly_usd)

    async def usage_summary(self, user_id: uuid.UUID) -> dict:
        now = datetime.now(UTC)
        day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        return {
            "daily_spend": await self.ledger.user_spend_since(user_id, day_start),
            "monthly_spend": await self.ledger.user_spend_since(user_id, month_start),
            "hub_monthly_spend": await self.ledger.hub_spend_since(month_start),
            "limits": self.budgets.model_dump(),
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

    def _provider_chain(self, tier: ModelTier) -> list[tuple[str, str, str]]:
        """Return list of (provider, base_url, model_id)."""
        chain: list[tuple[str, str, str]] = []
        # Prefer QCode for strong/coding; RouterAI for everyday cheap traffic
        if tier in (ModelTier.STRONG, ModelTier.STANDARD) and self.settings.qcode_api_key:
            chain.append(
                (
                    "qcode",
                    self.settings.qcode_base_url,
                    QCODE_TIER_MODELS[tier],
                )
            )
        if self.settings.routerai_api_key:
            chain.append(
                (
                    "routerai",
                    self.settings.routerai_base_url,
                    ROUTERAI_TIER_MODELS[tier],
                )
            )
        if self.settings.qcode_api_key and tier not in (ModelTier.STRONG, ModelTier.STANDARD):
            chain.append(
                (
                    "qcode",
                    self.settings.qcode_base_url,
                    QCODE_TIER_MODELS[tier],
                )
            )
        if self.settings.litellm_api_key and self.settings.litellm_base_url:
            chain.append(
                (
                    "litellm",
                    f"{self.settings.litellm_base_url.rstrip('/')}/v1",
                    TIER_MODELS[tier],
                )
            )
        return chain

    def _api_key_for(self, provider: str) -> str:
        if provider == "routerai":
            return self.settings.routerai_api_key
        if provider == "qcode":
            return self.settings.qcode_api_key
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
    ) -> ChatResult:
        import json

        resolved = self.resolve_tier(session_mode, tier, boost=boost)
        full_messages = list(messages)
        if system_extra:
            full_messages = [{"role": "system", "content": system_extra}, *full_messages]

        chain = self._provider_chain(resolved)
        if self.mock or not chain:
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
            )

        last_error: Exception | None = None
        total_pt = total_ct = 0
        total_cost = 0.0
        for provider, base_url, model in chain:
            try:
                working = list(full_messages)
                async with httpx.AsyncClient(timeout=120.0) as client:
                    for _round in range(max_tool_rounds if tools and tool_executor else 1):
                        payload: dict = {"model": model, "messages": working}
                        if tools and tool_executor:
                            payload["tools"] = tools
                            payload["tool_choice"] = "auto"
                        resp = await client.post(
                            f"{base_url.rstrip('/')}/chat/completions",
                            headers={"Authorization": f"Bearer {self._api_key_for(provider)}"},
                            json=payload,
                        )
                        resp.raise_for_status()
                        data = resp.json()
                        msg = data["choices"][0]["message"]
                        usage = data.get("usage") or {}
                        total_pt += int(usage.get("prompt_tokens") or 0)
                        total_ct += int(usage.get("completion_tokens") or 0)
                        total_cost += float(
                            usage.get("cost")
                            or self.estimate_cost(
                                resolved,
                                int(usage.get("prompt_tokens") or 0),
                                int(usage.get("completion_tokens") or 0),
                            )
                        )
                        tool_calls = msg.get("tool_calls") or []
                        if not tool_calls or not tool_executor:
                            content = msg.get("content") or ""
                            return ChatResult(
                                content=content,
                                model=f"{provider}:{model}",
                                tier=resolved,
                                prompt_tokens=total_pt,
                                completion_tokens=total_ct,
                                cost_usd=total_cost,
                                mocked=False,
                                provider=provider,
                            )
                        working.append(
                            {
                                "role": "assistant",
                                "content": msg.get("content"),
                                "tool_calls": tool_calls,
                            }
                        )
                        for tc in tool_calls:
                            fn = tc.get("function") or {}
                            name = fn.get("name") or ""
                            raw_args = fn.get("arguments") or "{}"
                            try:
                                args = json.loads(raw_args) if isinstance(raw_args, str) else raw_args
                            except json.JSONDecodeError:
                                args = {}
                            result = tool_executor(name, args)
                            working.append(
                                {
                                    "role": "tool",
                                    "tool_call_id": tc.get("id") or name,
                                    "content": json.dumps(result, ensure_ascii=False)[:14000],
                                }
                            )
                    # exhausted rounds — ask once more without tools
                    resp = await client.post(
                        f"{base_url.rstrip('/')}/chat/completions",
                        headers={"Authorization": f"Bearer {self._api_key_for(provider)}"},
                        json={"model": model, "messages": working},
                    )
                    resp.raise_for_status()
                    data = resp.json()
                    content = data["choices"][0]["message"].get("content") or ""
                    return ChatResult(
                        content=content,
                        model=f"{provider}:{model}",
                        tier=resolved,
                        prompt_tokens=total_pt,
                        completion_tokens=total_ct,
                        cost_usd=total_cost,
                        mocked=False,
                        provider=provider,
                    )
            except Exception as exc:  # noqa: BLE001
                last_error = exc
                continue

        reply = self._mock_reply(full_messages, resolved, session_mode)
        if last_error:
            reply += f"\n\n[provider-error] {last_error}"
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
        )

    def _mock_reply(self, messages: list[dict], tier: ModelTier, mode: str) -> str:
        last = next((m["content"] for m in reversed(messages) if m.get("role") == "user"), "")
        return (
            f"[mock:{tier.value}/{mode}] I received your message "
            f"({len(last)} chars). Configure RouterAI/QCode for live models."
        )
