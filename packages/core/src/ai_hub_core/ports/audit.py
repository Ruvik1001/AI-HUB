"""Audit port — append-only event sink; adapters write Postgres/Sentry, not domain."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Protocol


@dataclass(frozen=True)
class AuditRecord:
    action: str
    actor_type: str
    tenant_id: str | None = None
    actor_id: str | None = None
    resource_type: str | None = None
    resource_id: str | None = None
    outcome: str = "success"
    metadata: dict[str, Any] = field(default_factory=dict)
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


class AuditPort(Protocol):
    def record(self, event: AuditRecord) -> None: ...
