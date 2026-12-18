"""Persist incidents / telemetry — hub-scoped; survives API/worker restarts."""

from __future__ import annotations

import uuid
from typing import Any

from ai_hub_core.models import OpsIncident, OpsTelemetryEvent
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from ai_hub_ops.schema import (
    ActionLevel,
    Hypothesis,
    IncidentRecord,
    IncidentSeverity,
    IncidentStatus,
)
from ai_hub_ops.security import delivery_key


def _closed_statuses() -> set[str]:
    return {"resolved", "cancelled", "failed", "dead_letter"}


def incident_to_row_fields(hub_id: str, incident: IncidentRecord) -> dict[str, Any]:
    closed = incident.status.value in _closed_statuses()
    return {
        "id": uuid.UUID(incident.id) if incident.id else uuid.uuid4(),
        "hub_id": hub_id,
        "service": incident.service,
        "environment": incident.environment,
        "status": incident.status.value,
        "severity": incident.severity.value,
        "title": incident.title,
        "correlation_key": incident.correlation_key,
        "open_slot": "" if not closed else incident.id.replace("-", "")[:64],
        "timeline": list(incident.timeline or []),
        "evidence": list(incident.evidence or []),
        "hypotheses": [h.to_dict() for h in incident.hypotheses],
        "allowed_action_level": incident.allowed_action_level.value,
        "runbook_id": incident.runbook_id,
        "runbook_attempts": incident.runbook_attempts,
        "verification": dict(incident.verification or {}),
        "audit": list(incident.audit or []),
        "kill_switch": bool(incident.kill_switch),
        "meta": dict(incident.meta or {}),
        "task_id": uuid.UUID(incident.task_id) if incident.task_id else None,
    }


def row_to_incident(row: OpsIncident) -> IncidentRecord:
    hyps: list[Hypothesis] = []
    for h in row.hypotheses or []:
        if isinstance(h, dict):
            hyps.append(
                Hypothesis(
                    statement=str(h.get("statement") or ""),
                    confidence=float(h.get("confidence") or 0),
                    evidence_ids=list(h.get("evidence_ids") or []),
                    impact=str(h.get("impact") or ""),
                    next_steps=list(h.get("next_steps") or []),
                )
            )
    return IncidentRecord(
        id=str(row.id),
        hub_id=row.hub_id,
        service=row.service,
        environment=row.environment,
        status=IncidentStatus(row.status),
        severity=IncidentSeverity(row.severity),
        title=row.title,
        correlation_key=row.correlation_key,
        timeline=list(row.timeline or []),
        evidence=list(row.evidence or []),
        hypotheses=hyps,
        allowed_action_level=ActionLevel(row.allowed_action_level or "L0"),
        runbook_id=row.runbook_id,
        runbook_attempts=int(row.runbook_attempts or 0),
        verification=dict(row.verification or {}),
        audit=list(row.audit or []),
        task_id=str(row.task_id) if row.task_id else None,
        kill_switch=bool(row.kill_switch),
        meta=dict(row.meta or {}),
    )


async def try_mark_delivery(
    session: AsyncSession,
    *,
    hub_id: str,
    source: str,
    delivery_id: str,
    event_type: str = "",
    service: str = "",
    environment: str = "",
    incident_id: str | None = None,
    payload_meta: dict[str, Any] | None = None,
) -> bool:
    """Insert telemetry row. Return True if new; False if duplicate fingerprint."""
    fp = delivery_key(source, delivery_id)
    existing = await session.execute(
        select(OpsTelemetryEvent.id).where(
            OpsTelemetryEvent.hub_id == hub_id,
            OpsTelemetryEvent.delivery_fingerprint == fp,
        )
    )
    if existing.scalar_one_or_none() is not None:
        return False
    row = OpsTelemetryEvent(
        hub_id=hub_id,
        source=source,
        delivery_id=delivery_id,
        delivery_fingerprint=fp,
        event_type=event_type,
        service=service,
        environment=environment,
        incident_id=uuid.UUID(incident_id) if incident_id else None,
        payload_meta=dict(payload_meta or {}),
    )
    session.add(row)
    try:
        await session.flush()
        return True
    except IntegrityError:
        return False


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
    ok = await try_mark_delivery(
        session,
        hub_id=hub_id,
        source=source,
        delivery_id=delivery_id,
        event_type=event_type,
        service=service,
        environment=environment,
        incident_id=incident_id,
        payload_meta=payload_meta,
    )
    if not ok:
        return None
    q = await session.execute(
        select(OpsTelemetryEvent).where(
            OpsTelemetryEvent.hub_id == hub_id,
            OpsTelemetryEvent.delivery_fingerprint == delivery_key(source, delivery_id),
        )
    )
    return q.scalar_one_or_none()


async def upsert_incident(
    session: AsyncSession, *, hub_id: str, incident: IncidentRecord
) -> OpsIncident:
    fields = incident_to_row_fields(hub_id, incident)
    iid = fields["id"]
    q = await session.execute(
        select(OpsIncident).where(OpsIncident.id == iid, OpsIncident.hub_id == hub_id)
    )
    row = q.scalar_one_or_none()
    if row:
        for k, v in fields.items():
            if k == "id":
                continue
            setattr(row, k, v)
    else:
        row = OpsIncident(**fields)
        session.add(row)
    await session.flush()
    return row


async def load_open_incidents(session: AsyncSession, *, hub_id: str) -> list[IncidentRecord]:
    q = await session.execute(
        select(OpsIncident).where(
            OpsIncident.hub_id == hub_id,
            OpsIncident.open_slot == "",
        )
    )
    return [row_to_incident(r) for r in q.scalars().all()]


async def load_incident(
    session: AsyncSession, *, hub_id: str, incident_id: str
) -> IncidentRecord | None:
    try:
        iid = uuid.UUID(incident_id)
    except ValueError:
        return None
    q = await session.execute(
        select(OpsIncident).where(OpsIncident.id == iid, OpsIncident.hub_id == hub_id)
    )
    row = q.scalar_one_or_none()
    return row_to_incident(row) if row else None


async def list_incidents_db(
    session: AsyncSession, *, hub_id: str, limit: int = 100
) -> list[IncidentRecord]:
    q = await session.execute(
        select(OpsIncident)
        .where(OpsIncident.hub_id == hub_id)
        .order_by(OpsIncident.updated_at.desc())
        .limit(limit)
    )
    return [row_to_incident(r) for r in q.scalars().all()]
