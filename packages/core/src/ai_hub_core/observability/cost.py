"""Cost / token observability — only when exact numbers are known.

High-cardinality dimensions (tenant/project/job) go to structured cost events,
not Prometheus labels. Metric labels stay provider-only.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from typing import Any

from ai_hub_core.observability.metrics import METRICS
from ai_hub_core.observability.sanitize import sanitize_attributes

_EVENTS: list[dict[str, Any]] = []
_LOCK = threading.Lock()
_MAX = 2000


@dataclass
class CostEvent:
    provider: str
    tokens_in: int = 0
    tokens_out: int = 0
    cost_usd: float | None = None
    tenant_id: str | None = None
    project_id: str | None = None
    agent_id: str | None = None
    skill_id: str | None = None
    job_id: str | None = None
    model: str | None = None
    at: float = field(default_factory=time.time)

    def to_dict(self) -> dict[str, Any]:
        return sanitize_attributes(
            {
                "provider": self.provider,
                "tokens_in": self.tokens_in,
                "tokens_out": self.tokens_out,
                "cost_usd": self.cost_usd,
                "tenant_id": self.tenant_id,
                "project_id": self.project_id,
                "agent_id": self.agent_id,
                "skill_id": self.skill_id,
                "job_id": self.job_id,
                "model": self.model,
                "at": self.at,
            }
        )


def record_cost(event: CostEvent) -> None:
    """Record exact usage when known; skip if cost_usd and tokens are both empty."""
    if event.cost_usd is None and event.tokens_in == 0 and event.tokens_out == 0:
        return
    with _LOCK:
        _EVENTS.append(event.to_dict())
        if len(_EVENTS) > _MAX:
            del _EVENTS[: len(_EVENTS) - _MAX]
        with METRICS._lock:
            if event.cost_usd is not None:
                METRICS.cost_usd.inc({"provider": event.provider[:64]}, float(event.cost_usd))
            if event.tokens_in:
                METRICS.tokens.inc({"provider": event.provider[:64], "outcome": "in"}, float(event.tokens_in))
            if event.tokens_out:
                METRICS.tokens.inc({"provider": event.provider[:64], "outcome": "out"}, float(event.tokens_out))


def recent_cost_events(*, tenant_id: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
    with _LOCK:
        items = list(_EVENTS)
    if tenant_id:
        items = [e for e in items if e.get("tenant_id") == tenant_id]
    return items[-limit:]


def cost_rollup_by_provider() -> dict[str, dict[str, float]]:
    with _LOCK:
        items = list(_EVENTS)
    out: dict[str, dict[str, float]] = {}
    for e in items:
        p = str(e.get("provider") or "unknown")
        bucket = out.setdefault(p, {"cost_usd": 0.0, "tokens_in": 0.0, "tokens_out": 0.0})
        if e.get("cost_usd") is not None:
            bucket["cost_usd"] += float(e["cost_usd"])
        bucket["tokens_in"] += float(e.get("tokens_in") or 0)
        bucket["tokens_out"] += float(e.get("tokens_out") or 0)
    return out
