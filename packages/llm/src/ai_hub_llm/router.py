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


TIER_MODELS: dict[ModelTier, str] = {
    ModelTier.NANO: "hub/nano",
    ModelTier.CHEAP: "hub/cheap",
    ModelTier.STANDARD: "hub/standard",
    ModelTier.STRONG: "hub/strong",
    ModelTier.EMBED: "hub/embed",
}

# Approximate USD per 1M tokens (in/out) for offline/mock cost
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


class ModelRouter:
    def __init__(self, settings: Settings, mock: bool = False):
        self.settings = settings
        self.mock = mock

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

    async def chat(
        self,
        *,
        messages: list[dict],
        session_mode: str = "ask",
        tier: str | None = None,
        boost: bool = False,
        system_extra: str | None = None,
    ) -> ChatResult:
        resolved = self.resolve_tier(session_mode, tier, boost=boost)
        model = TIER_MODELS[resolved]
        full_messages = list(messages)
        if system_extra:
            full_messages = [{"role": "system", "content": system_extra}, *full_messages]

        if self.mock or not self.settings.litellm_api_key:
            reply = self._mock_reply(full_messages, resolved, session_mode)
            pt, ct = max(len(str(full_messages)) // 4, 1), max(len(reply) // 4, 1)
            return ChatResult(
                content=reply,
                model=model,
                tier=resolved,
                prompt_tokens=pt,
                completion_tokens=ct,
                cost_usd=self.estimate_cost(resolved, pt, ct),
                mocked=True,
            )

        try:
            async with httpx.AsyncClient(timeout=60.0) as client:
                resp = await client.post(
                    f"{self.settings.litellm_base_url.rstrip('/')}/v1/chat/completions",
                    headers={"Authorization": f"Bearer {self.settings.litellm_api_key}"},
                    json={"model": model, "messages": full_messages},
                )
                resp.raise_for_status()
                data = resp.json()
                content = data["choices"][0]["message"]["content"]
                usage = data.get("usage") or {}
                pt = int(usage.get("prompt_tokens") or 0)
                ct = int(usage.get("completion_tokens") or 0)
                cost = float(usage.get("cost") or self.estimate_cost(resolved, pt, ct))
                return ChatResult(
                    content=content,
                    model=model,
                    tier=resolved,
                    prompt_tokens=pt,
                    completion_tokens=ct,
                    cost_usd=cost,
                    mocked=False,
                )
        except Exception:
            reply = self._mock_reply(full_messages, resolved, session_mode)
            pt, ct = max(len(str(full_messages)) // 4, 1), max(len(reply) // 4, 1)
            return ChatResult(
                content=reply,
                model=model,
                tier=resolved,
                prompt_tokens=pt,
                completion_tokens=ct,
                cost_usd=self.estimate_cost(resolved, pt, ct),
                mocked=True,
            )

    def _mock_reply(self, messages: list[dict], tier: ModelTier, mode: str) -> str:
        last = next((m["content"] for m in reversed(messages) if m.get("role") == "user"), "")
        return (
            f"[mock:{tier.value}/{mode}] I received your message "
            f"({len(last)} chars). Configure LiteLLM for live models."
        )
