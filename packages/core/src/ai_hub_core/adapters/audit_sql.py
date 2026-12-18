"""SQLAlchemy adapter for AuditPort — persistence stays in Identity/Audit owner (core)."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ai_hub_core.audit import write_audit
from ai_hub_core.ports.audit import AuditPort, AuditRecord


class SqlAuditAdapter(AuditPort):
    """Buffers audit records; flush via async write on the owner session."""

    def __init__(self, session: AsyncSession | None = None) -> None:
        self._session = session
        self._pending: list[AuditRecord] = []

    def record(self, event: AuditRecord) -> None:
        # Sync Protocol surface — queue for async flush by application layer
        self._pending.append(event)

    async def flush(self, session: AsyncSession | None = None) -> list[Any]:
        sess = session or self._session
        if sess is None:
            raise RuntimeError("SqlAuditAdapter requires AsyncSession to flush")
        written = []
        while self._pending:
            ev = self._pending.pop(0)
            uid = uuid.UUID(ev.actor_id) if ev.actor_id else None
            resource = None
            if ev.resource_type and ev.resource_id:
                resource = f"{ev.resource_type}:{ev.resource_id}"
            elif ev.resource_type:
                resource = ev.resource_type
            row = await write_audit(
                sess,
                hub_id=ev.tenant_id or "unknown",
                action=ev.action,
                user_id=uid,
                resource=resource,
                details={
                    "outcome": ev.outcome,
                    "actor_type": ev.actor_type,
                    **(ev.metadata or {}),
                },
            )
            written.append(row)
        return written
