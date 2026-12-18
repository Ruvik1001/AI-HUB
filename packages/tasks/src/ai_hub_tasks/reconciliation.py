"""Reconciliation — find orphaned / stuck / expired-lease jobs for operator review."""

from __future__ import annotations

import time
from typing import Any

from ai_hub_core.models import Task
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ai_hub_tasks.state_machine import TaskStatus

STUCK_RUNNING_SEC = 30 * 60  # 30m without successful progress
ORPHAN_QUEUED_SEC = 15 * 60


async def scan_anomalies(
    session: AsyncSession,
    *,
    now: float | None = None,
    limit: int = 200,
) -> dict[str, Any]:
    """Detect stuck RUNNING, expired leases, long-queued, dead letters."""
    ts = now if now is not None else time.time()
    result = await session.execute(
        select(Task)
        .where(
            Task.status.in_(
                [
                    TaskStatus.RUNNING.value,
                    TaskStatus.QUEUED.value,
                    TaskStatus.RETRY.value,
                    TaskStatus.DEAD_LETTER.value,
                ]
            )
        )
        .limit(limit)
    )
    expired_lease: list[str] = []
    stuck_running: list[str] = []
    long_queued: list[str] = []
    dead_letters: list[dict[str, Any]] = []
    for task in result.scalars().all():
        tid = str(task.id)
        lease = task.lease_until
        if lease is None:
            cp = task.checkpoint or {}
            lease = cp.get("lease_until")
        if task.status == TaskStatus.RUNNING.value:
            if lease is not None and float(lease) <= ts:
                expired_lease.append(tid)
            hb = float((task.checkpoint or {}).get("heartbeat_at") or task.queued_at or 0)
            if hb and (ts - hb) > STUCK_RUNNING_SEC:
                stuck_running.append(tid)
            elif lease is not None and (float(lease) + STUCK_RUNNING_SEC) < ts:
                stuck_running.append(tid)
        if task.status in {TaskStatus.QUEUED.value, TaskStatus.RETRY.value}:
            age_base = float(task.queued_at or 0) or (
                task.created_at.timestamp() if task.created_at else 0
            )
            if age_base and (ts - age_base) > ORPHAN_QUEUED_SEC:
                # only if next_run already due
                nra = task.next_run_at
                if nra is None or float(nra) <= ts:
                    long_queued.append(tid)
        if task.status == TaskStatus.DEAD_LETTER.value:
            dead_letters.append(
                {
                    "id": tid,
                    "hub_id": task.hub_id,
                    "reason": task.dead_letter_reason,
                    "attempts": task.attempts,
                }
            )
    return {
        "ok": True,
        "scanned_at": ts,
        "expired_lease": expired_lease,
        "stuck_running": stuck_running,
        "long_queued": long_queued,
        "dead_letters": dead_letters,
        "operator_review": sorted(set(stuck_running) | {d["id"] for d in dead_letters}),
    }


async def recover_expired_leases(
    session: AsyncSession,
    *,
    now: float | None = None,
    limit: int = 100,
) -> list[Task]:
    """Mark expired RUNNING → RETRY and clear lease (caller re-enqueues via outbox)."""
    ts = now if now is not None else time.time()
    result = await session.execute(
        select(Task).where(Task.status == TaskStatus.RUNNING.value).limit(limit)
    )
    recovered: list[Task] = []
    for task in result.scalars().all():
        lease = task.lease_until
        if lease is None:
            lease = (task.checkpoint or {}).get("lease_until")
        if lease is None or float(lease) > ts:
            continue
        if task.cancel_requested:
            task.status = TaskStatus.CANCELLED.value
            task.result = {
                **(task.result or {}),
                "ok": False,
                "error": "cancelled",
                "cancel_mode": task.cancel_mode or "best_effort",
            }
        else:
            task.status = TaskStatus.RETRY.value
            task.next_run_at = ts  # immediate eligibility
        task.lease_owner = None
        task.lease_until = None
        cp = dict(task.checkpoint or {})
        cp["stale_requeued"] = True
        cp.pop("lease_until", None)
        cp.pop("lease_owner", None)
        task.checkpoint = cp
        recovered.append(task)
    await session.flush()
    return recovered
