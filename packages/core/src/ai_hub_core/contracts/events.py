"""Async command/event envelope shared by workers and outbox."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from pydantic import BaseModel, Field

EVENT_SCHEMA_VERSION = "1"


class EventEnvelope(BaseModel):
    """Wire format for outbox/inbox and inter-process commands.

    Breaking changes require schema_version bump + expand/contract (ADR-004).
    """

    event_id: str = Field(default_factory=lambda: str(uuid4()))
    event_type: str
    schema_version: str = EVENT_SCHEMA_VERSION
    tenant_id: str = Field(description="Hub id (tenancy key)")
    project_id: str | None = None
    trace_id: str | None = None
    occurred_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    idempotency_key: str | None = None
    payload: dict[str, Any] = Field(default_factory=dict)

    def to_outbox_row(self) -> dict[str, Any]:
        """Map to task_outbox columns without leaking ORM."""
        return {
            "event_type": self.event_type,
            "hub_id": self.tenant_id,
            "aggregate_id": self.idempotency_key or self.event_id,
            "payload": {
                "schema_version": self.schema_version,
                "event_id": self.event_id,
                "trace_id": self.trace_id,
                "project_id": self.project_id,
                "occurred_at": self.occurred_at.isoformat(),
                "idempotency_key": self.idempotency_key,
                **self.payload,
            },
        }
