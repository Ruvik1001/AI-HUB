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
        self, tier: ModelTier, *, operator_mode: bool = False
    ) -> list[tuple[str, str, str]]:
        """Return list of (provider, base_url, model_id)."""
        chain: list[tuple[str, str, str]] = []
        # RouterAI first for strong (reliable OpenAI-compat models); QCode as coding fallback
        if self.settings.routerai_api_key:
            chain.append(
                (
                    "routerai",
                    self.settings.routerai_base_url,
                    self._model_for("routerai", tier, operator_mode=operator_mode),
                )
            )
        if self.settings.qcode_api_key:
            chain.append(
                (
                    "qcode",
                    self.settings.qcode_base_url,
                    self._model_for("qcode", tier, operator_mode=operator_mode),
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
        abort_check=None,
        thinking_level: str = "auto",
        request_timeout: float = 120.0,
        operator_mode: bool = False,
    ) -> ChatResult:
        import json

        def _check_abort() -> None:
            if abort_check and abort_check():
                raise RequestAborted("Request aborted by operator")

        resolved = self.resolve_tier(session_mode, tier, boost=boost)
        think = (thinking_level or "auto").lower()
        full_messages = list(messages)
        if system_extra:
            full_messages = [{"role": "system", "content": system_extra}, *full_messages]

        chain = self._provider_chain(resolved, operator_mode=operator_mode)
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
            )

        last_error: Exception | None = None
        total_pt = total_ct = 0
        total_cost = 0.0
        pending_approvals: list[dict] = []
        tool_trace: list[dict] = []
        reasoning_chunks: list[str] = []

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
            )

        for provider, base_url, model in chain:
            try:
                working = list(full_messages)
                timeout = max(30.0, float(request_timeout or 120.0))
                async with httpx.AsyncClient(timeout=timeout) as client:
                    for _round in range(max_tool_rounds if tools and tool_executor else 1):
                        _check_abort()
                        payload: dict = {"model": model, "messages": working}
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
                        resp = await client.post(
                            f"{base_url.rstrip('/')}/chat/completions",
                            headers={"Authorization": f"Bearer {self._api_key_for(provider)}"},
                            json=payload,
                        )
                        if resp.status_code == 400 and (
                            "reasoning_effort" in payload or "service_tier" in payload
                        ):
                            payload.pop("reasoning_effort", None)
                            payload.pop("service_tier", None)
                            resp = await client.post(
                                f"{base_url.rstrip('/')}/chat/completions",
                                headers={"Authorization": f"Bearer {self._api_key_for(provider)}"},
                                json=payload,
                            )
                        _check_abort()
                        resp.raise_for_status()
                        data = resp.json()
                        msg = data["choices"][0]["message"]
                        _capture_reasoning(msg)
                        usage = data.get("usage") or {}
                        step_pt = int(usage.get("prompt_tokens") or 0)
                        step_ct = int(usage.get("completion_tokens") or 0)
                        total_pt += step_pt
                        total_ct += step_ct
                        total_cost += self._cost_from_usage(resolved, usage, step_pt, step_ct)
                        tool_calls = list(msg.get("tool_calls") or [])
                        # Recover DSML / XML tool markup when provider put it in content
                        if not tool_calls and tool_executor and msg.get("content"):
                            try:
                                from ai_hub_agents.tool_parse import extract_tool_calls_from_content

                                tool_calls = extract_tool_calls_from_content(msg.get("content"))
                            except Exception:  # noqa: BLE001
                                tool_calls = []
                        if not tool_calls or not tool_executor:
                            content = msg.get("content") or ""
                            # Never dump raw DSML / <tool_call> into the user chat
                            try:
                                from ai_hub_agents.tool_parse import (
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
                            return _finish(content, provider=provider, model=model)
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
                        from ai_hub_agents.tool_parse import strip_tool_markup

                        content = strip_tool_markup(content) or content
                    except Exception:  # noqa: BLE001
                        pass
                    return _finish(content, provider=provider, model=model)
            except Exception as exc:  # noqa: BLE001
                last_error = exc
                continue

        if last_error:
            reply = (
                f"Не удалось вызвать LLM (tier={resolved.value}). "
                f"Проверьте model id / ключи RouterAI·QCode.\n"
                f"Последняя ошибка: {last_error}"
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
        )

    def _mock_reply(self, messages: list[dict], tier: ModelTier, mode: str) -> str:
        last = next((m["content"] for m in reversed(messages) if m.get("role") == "user"), "")
        return (
            f"[mock:{tier.value}/{mode}] I received your message "
            f"({len(last)} chars). Configure RouterAI/QCode for live models."
        )
