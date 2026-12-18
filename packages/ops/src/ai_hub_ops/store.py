"""Optional persistence of incidents / telemetry (hub-scoped)."""

from __future__ import annotations

import uuid
from typing import Any

from ai_hub_core.models import OpsIncident, OpsTelemetryEvent
from sqlalchemy.ext.asyncio import AsyncSession

from ai_hub_ops.schema import IncidentRecord
from ai_hub_ops.security import delivery_key


async def persist_telemetry(
    session: AsyncSession,
    *,
    hub_id: str,
    source: str,
    delivery_id: str,
    event_type: str,
    service: str,
    environment: str,
    incident_id: str | None,
    payload_meta: dict[str, Any],
) -> OpsTelemetryEvent | None:
    fp = delivery_key(source, delivery_id)
    row = OpsTelemetryEvent(
        hub_id=hub_id,
        source=source,
        delivery_id=delivery_id,
        delivery_fingerprint=fp,
        event_type=event_type,
        service=service,
        environment=environment,
        incident_id=uuid.UUID(incident_id) if incident_id else None,
        payload_meta=payload_meta,
    )
    session.add(row)
    try:
        await session.flush()
    except Exception:
        await session.rollback()
        return None
    return row


async def upsert_incident(session: AsyncSession, *, hub_id: str, incident: IncidentRecord) -> OpsIncident:
    row = OpsIncident(
        id=uuid.UUID(incident.id) if incident.id else uuid.uuid4(),
        hub_id=hub_id,
        service=incident.service,
        environment=incident.environment,
        status=incident.status.value,
        severity=incident.severity.value,
        title=incident.title,
        correlation_key=incident.correlation_key,
        open_slot=""
        if incident.status.value
        not in {"resolved", "cancelled", "failed", "dead_letter"}
        else incident.id.replace("-", "")[:64],
        timeline=incident.timeline,
        evidence=incident.evidence,
        hypotheses=[h.to_dict() for h in incident.hypotheses],
        allowed_action_level=incident.allowed_action_level.value,
        runbook_id=incident.runbook_id,
        runbook_attempts=incident.runbook_attempts,
        verification=incident.verification,
        audit=incident.audit,
        kill_switch=incident.kill_switch,
        meta=incident.meta,
    )
    await session.merge(row)
    await session.flush()
    return row
