from __future__ import annotations

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from ai_hub_core.models import AuditLog


async def write_audit(
    session: AsyncSession,
    *,
    hub_id: str,
    action: str,
    user_id: uuid.UUID | None = None,
    resource: str | None = None,
    details: dict | None = None,
) -> AuditLog:
    entry = AuditLog(
        hub_id=hub_id,
        user_id=user_id,
        action=action,
        resource=resource,
        details=details or {},
    )
    session.add(entry)
    await session.flush()
    return entry
