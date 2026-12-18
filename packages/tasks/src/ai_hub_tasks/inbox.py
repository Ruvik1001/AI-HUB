"""Inbox — duplicate delivery of commands/webhooks/side effects returns prior result."""

from __future__ import annotations

import hashlib
import json
from typing import Any

from ai_hub_core.models import TaskInbox
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession


def payload_hash(payload: dict[str, Any] | None) -> str:
    raw = json.dumps(payload or {}, sort_keys=True, default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]


async def get_inbox(
    session: AsyncSession, *, hub_id: str, idempotency_key: str
) -> TaskInbox | None:
    result = await session.execute(
        select(TaskInbox).where(
            TaskInbox.hub_id == hub_id, TaskInbox.idempotency_key == idempotency_key
        )
    )
    return result.scalar_one_or_none()


async def record_inbox(
    session: AsyncSession,
    *,
    hub_id: str,
    idempotency_key: str,
    result: dict[str, Any],
    source: str = "side_effect",
    payload: dict[str, Any] | None = None,
) -> tuple[TaskInbox, bool]:
    """Insert inbox row. Returns (row, created). Duplicate → existing row, created=False."""
    existing = await get_inbox(session, hub_id=hub_id, idempotency_key=idempotency_key)
    if existing:
        return existing, False
    row = TaskInbox(
        hub_id=hub_id,
        idempotency_key=idempotency_key,
        source=source,
        payload_hash=payload_hash(payload),
        result=result,
    )
    try:
        async with session.begin_nested():
            session.add(row)
            await session.flush()
        return row, True
    except Exception:  # noqa: BLE001 — unique race under concurrent delivery
        existing = await get_inbox(session, hub_id=hub_id, idempotency_key=idempotency_key)
        if existing:
            return existing, False
        raise


async def begin_side_effect(
    session: AsyncSession,
    *,
    hub_id: str,
    effect_key: str,
) -> dict[str, Any] | None:
    """If effect already acked, return prior result (skip re-execution)."""
    row = await get_inbox(session, hub_id=hub_id, idempotency_key=effect_key)
    if row:
        return dict(row.result or {})
    return None


async def ack_side_effect(
    session: AsyncSession,
    *,
    hub_id: str,
    effect_key: str,
    result: dict[str, Any],
    payload: dict[str, Any] | None = None,
) -> bool:
    """Ack after external side effect succeeded. True if this call recorded the ack."""
    _, created = await record_inbox(
        session,
        hub_id=hub_id,
        idempotency_key=effect_key,
        result=result,
        source="side_effect",
        payload=payload,
    )
    return created
