"""Cost optimizer — estimated vs confirmed spend/savings (Stage 7)."""

from __future__ import annotations

import time
from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class CostEvent:
    """Single inference cost observation."""

    at: float
    project_id: str = ""
    user_id: str = ""
    agent_id: str = ""
    task_type: str = ""
    model: str = ""
    provider: str = ""
    executor: str = ""
    prompt_tokens: int = 0
    completion_tokens: int = 0
    estimated_cost_usd: float = 0.0
    confirmed_cost_usd: float | None = None
    estimated_savings_usd: float = 0.0  # vs baseline cloud tier
    confirmed_savings_usd: float | None = None
    fallback_used: bool = False
    error: bool = False
    local_wall_sec: float | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class CostAggregate:
    period_start: float
    period_end: float
    events: int = 0
    estimated_spend_usd: float = 0.0
    confirmed_spend_usd: float = 0.0
    estimated_savings_usd: float = 0.0
    confirmed_savings_usd: float = 0.0
    errors: int = 0
    fallbacks: int = 0
    by_project: dict[str, float] = field(default_factory=dict)
    by_user: dict[str, float] = field(default_factory=dict)
    by_agent: dict[str, float] = field(default_factory=dict)
    by_task_type: dict[str, float] = field(default_factory=dict)
    by_model: dict[str, float] = field(default_factory=dict)
    by_provider: dict[str, float] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class CostOptimizer:
    """
    In-process analytics (no DB migration). Separates estimated vs confirmed.
    Confirmed savings only when provider usage was present (not estimated).
    """

    def __init__(self, *, cloud_baseline_per_1m: tuple[float, float] = (2.0, 8.0)) -> None:
        self._events: list[CostEvent] = []
        self._baseline_in, self._baseline_out = cloud_baseline_per_1m

    def estimate_cloud_baseline(self, prompt_tokens: int, completion_tokens: int) -> float:
        return (prompt_tokens / 1_000_000) * self._baseline_in + (
            completion_tokens / 1_000_000
        ) * self._baseline_out

    def record(
        self,
        *,
        estimated_cost_usd: float,
        confirmed_cost_usd: float | None = None,
        usage_missing: bool = False,
        prompt_tokens: int = 0,
        completion_tokens: int = 0,
        project_id: str = "",
        user_id: str = "",
        agent_id: str = "",
        task_type: str = "",
        model: str = "",
        provider: str = "",
        executor: str = "",
        fallback_used: bool = False,
        error: bool = False,
        local_wall_sec: float | None = None,
    ) -> CostEvent:
        baseline = self.estimate_cloud_baseline(prompt_tokens, completion_tokens)
        spend_est = float(estimated_cost_usd)
        est_savings = max(0.0, baseline - spend_est)
        confirmed: float | None = None
        conf_savings: float | None = None
        if confirmed_cost_usd is not None and not usage_missing:
            confirmed = float(confirmed_cost_usd)
            conf_savings = max(0.0, baseline - confirmed)
        elif executor in {"device", "colocated_local", "mock"} and not error:
            # Local/mock: confirmed spend is 0 cloud $ when we trust the path
            if confirmed_cost_usd is None:
                confirmed = 0.0 if executor != "mock" else spend_est
                conf_savings = max(0.0, baseline - confirmed) if executor != "mock" else None

        ev = CostEvent(
            at=time.time(),
            project_id=project_id,
            user_id=user_id,
            agent_id=agent_id,
            task_type=task_type,
            model=model,
            provider=provider,
            executor=executor,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            estimated_cost_usd=spend_est,
            confirmed_cost_usd=confirmed,
            estimated_savings_usd=est_savings,
            confirmed_savings_usd=conf_savings,
            fallback_used=fallback_used,
            error=error,
            local_wall_sec=local_wall_sec,
        )
        self._events.append(ev)
        return ev

    def analytics(
        self,
        *,
        since: float | None = None,
        until: float | None = None,
        project_id: str | None = None,
        user_id: str | None = None,
        agent_id: str | None = None,
        task_type: str | None = None,
        model: str | None = None,
        provider: str | None = None,
    ) -> CostAggregate:
        t0 = since or 0.0
        t1 = until or (time.time() + 1)
        rows = [e for e in self._events if t0 <= e.at <= t1]
        if project_id is not None:
            rows = [e for e in rows if e.project_id == project_id]
        if user_id is not None:
            rows = [e for e in rows if e.user_id == user_id]
        if agent_id is not None:
            rows = [e for e in rows if e.agent_id == agent_id]
        if task_type is not None:
            rows = [e for e in rows if e.task_type == task_type]
        if model is not None:
            rows = [e for e in rows if e.model == model]
        if provider is not None:
            rows = [e for e in rows if e.provider == provider]

        agg = CostAggregate(period_start=t0, period_end=t1, events=len(rows))
        for e in rows:
            spend = e.confirmed_cost_usd if e.confirmed_cost_usd is not None else e.estimated_cost_usd
            agg.estimated_spend_usd += e.estimated_cost_usd
            if e.confirmed_cost_usd is not None:
                agg.confirmed_spend_usd += e.confirmed_cost_usd
            agg.estimated_savings_usd += e.estimated_savings_usd
            if e.confirmed_savings_usd is not None:
                agg.confirmed_savings_usd += e.confirmed_savings_usd
            if e.error:
                agg.errors += 1
            if e.fallback_used:
                agg.fallbacks += 1

            def _add(bucket: dict[str, float], key: str, val: float) -> None:
                if not key:
                    key = "_"
                bucket[key] = bucket.get(key, 0.0) + val

            _add(agg.by_project, e.project_id, spend)
            _add(agg.by_user, e.user_id, spend)
            _add(agg.by_agent, e.agent_id, spend)
            _add(agg.by_task_type, e.task_type, spend)
            _add(agg.by_model, e.model, spend)
            _add(agg.by_provider, e.provider, spend)
        return agg
