"""Transactional outbox — publish after commit; dispatcher is best-effort to broker."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from ai_hub_core.models import TaskOutbox
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession


async def enqueue_outbox(
    session: AsyncSession,
    *,
    hub_id: str,
    aggregate_id: str,
    event_type: str,
    payload: dict[str, Any] | None = None,
    aggregate_type: str = "task",
) -> TaskOutbox:
    row = TaskOutbox(
        hub_id=hub_id,
        aggregate_type=aggregate_type,
        aggregate_id=str(aggregate_id),
        event_type=event_type,
        payload=payload or {},
    )
    session.add(row)
    await session.flush()
    return row


async def list_unpublished(session: AsyncSession, *, limit: int = 50) -> list[TaskOutbox]:
    result = await session.execute(
        select(TaskOutbox)
        .where(TaskOutbox.published_at.is_(None))
        .order_by(TaskOutbox.created_at.asc())
        .limit(limit)
    )
    return list(result.scalars().all())


async def mark_published(session: AsyncSession, row: TaskOutbox) -> None:
    row.published_at = datetime.now(UTC)
    await session.flush()


async def mark_publish_failed(session: AsyncSession, row: TaskOutbox, error: str) -> None:
    row.attempts = int(row.attempts or 0) + 1
    row.last_error = (error or "")[:500]
    await session.flush()


async def dispatch_outbox_to_arq(
    session: AsyncSession,
    *,
    enqueue_fn,
    limit: int = 50,
) -> dict[str, Any]:
    """Drain unpublished outbox rows via enqueue_fn(task_id, hub_id, user_id) -> dict."""
    rows = await list_unpublished(session, limit=limit)
    published = 0
    failed = 0
    for row in rows:
        payload = row.payload or {}
        try:
            out = await enqueue_fn(
                task_id=str(payload.get("task_id") or row.aggregate_id),
                hub_id=str(payload.get("hub_id") or row.hub_id),
                user_id=str(payload.get("user_id") or ""),
            )
            if out.get("ok"):
                await mark_published(session, row)
                published += 1
            else:
                await mark_publish_failed(session, row, str(out.get("error") or "enqueue_failed"))
                failed += 1
        except Exception as exc:  # noqa: BLE001
            await mark_publish_failed(session, row, f"{type(exc).__name__}:{exc}")
            failed += 1
    return {"ok": True, "published": published, "failed": failed, "scanned": len(rows)}
