"""Per-tenant concurrency limits, fair scheduling hints, backpressure."""

from __future__ import annotations

import os
from collections import defaultdict
from typing import Any

from ai_hub_core.models import Task
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ai_hub_tasks.state_machine import TaskStatus

DEFAULT_TENANT_LIMIT = int(os.getenv("AIHUB_TASK_TENANT_CONCURRENCY", "5"))
GLOBAL_LIMIT = int(os.getenv("AIHUB_TASK_GLOBAL_CONCURRENCY", "50"))


async def running_count(session: AsyncSession, *, hub_id: str | None = None) -> int:
    q = select(func.count()).select_from(Task).where(Task.status == TaskStatus.RUNNING.value)
    if hub_id:
        q = q.where(Task.hub_id == hub_id)
    result = await session.execute(q)
    return int(result.scalar_one() or 0)


async def can_claim_for_tenant(
    session: AsyncSession,
    *,
    hub_id: str,
    tenant_limit: int = DEFAULT_TENANT_LIMIT,
    global_limit: int = GLOBAL_LIMIT,
) -> tuple[bool, str]:
    g = await running_count(session)
    if g >= global_limit:
        return False, "global_backpressure"
    t = await running_count(session, hub_id=hub_id)
    if t >= tenant_limit:
        return False, "tenant_concurrency_limit"
    return True, "ok"


async def fair_pick_queued(
    session: AsyncSession,
    *,
    limit: int = 20,
    now: float,
) -> list[Task]:
    """Round-robin-ish: oldest queued/retry per hub, respecting next_run_at."""
    result = await session.execute(
        select(Task)
        .where(
            Task.status.in_([TaskStatus.QUEUED.value, TaskStatus.RETRY.value]),
        )
        .order_by(func.coalesce(Task.queued_at, 0.0).asc(), Task.created_at.asc())
        .limit(limit * 3)
    )
    rows = list(result.scalars().all())
    by_hub: dict[str, list[Task]] = defaultdict(list)
    for t in rows:
        nra = t.next_run_at
        if nra is not None and float(nra) > now:
            continue
        by_hub[t.hub_id].append(t)
    # Interleave hubs for fairness
    out: list[Task] = []
    hubs = list(by_hub.keys())
    idx = 0
    while hubs and len(out) < limit:
        hub = hubs[idx % len(hubs)]
        bucket = by_hub[hub]
        if not bucket:
            hubs.pop(idx % len(hubs))
            continue
        out.append(bucket.pop(0))
        idx += 1
    return out


def queue_age_sec(task: Task, *, now: float) -> float | None:
    q = task.queued_at
    if q is None:
        return None
    return max(0.0, now - float(q))


def concurrency_public_stats(by_hub_running: dict[str, int], ages: list[float]) -> dict[str, Any]:
    return {
        "running_by_hub": dict(by_hub_running),
        "queue_age_p50": _percentile(ages, 50),
        "queue_age_p95": _percentile(ages, 95),
        "queue_age_max": max(ages) if ages else 0.0,
        "tenant_limit": DEFAULT_TENANT_LIMIT,
        "global_limit": GLOBAL_LIMIT,
    }


def _percentile(values: list[float], p: int) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    k = max(0, min(len(s) - 1, int(round((p / 100) * (len(s) - 1)))))
    return s[k]
