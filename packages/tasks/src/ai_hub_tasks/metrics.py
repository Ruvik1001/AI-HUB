"""Job queue metrics helpers (Prometheus-friendly dicts)."""

from __future__ import annotations

import time
from typing import Any

from ai_hub_core.models import Task
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ai_hub_tasks.concurrency import concurrency_public_stats, queue_age_sec
from ai_hub_tasks.state_machine import TaskStatus


async def collect_job_metrics(session: AsyncSession) -> dict[str, Any]:
    now = time.time()
    by_status: dict[str, int] = {}
    for st in TaskStatus:
        result = await session.execute(
            select(func.count()).select_from(Task).where(Task.status == st.value)
        )
        by_status[st.value] = int(result.scalar_one() or 0)

    running = await session.execute(
        select(Task.hub_id, func.count())
        .where(Task.status == TaskStatus.RUNNING.value)
        .group_by(Task.hub_id)
    )
    by_hub = {str(h): int(c) for h, c in running.all()}

    queued = await session.execute(
        select(Task).where(Task.status.in_([TaskStatus.QUEUED.value, TaskStatus.RETRY.value])).limit(500)
    )
    ages = []
    for t in queued.scalars().all():
        a = queue_age_sec(t, now=now)
        if a is not None:
            ages.append(a)

    return {
        "tasks_by_status": by_status,
        **concurrency_public_stats(by_hub, ages),
        "collected_at": now,
    }
