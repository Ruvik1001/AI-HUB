"""Unified durable job envelope — Postgres row + checkpoint projection.

Broker (Redis/ARQ) is delivery only. Exactly-once end-to-end is impossible across
external side effects; handlers must be idempotent via inbox keys.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from dataclasses import asdict, dataclass, field
from typing import Any

from ai_hub_tasks.state_machine import TaskStatus

JOB_SCHEMA_VERSION = "1"

# Secrets never returned in API/diagnostics
_REDACT_KEYS = frozenset(
    {
        "token",
        "access_token",
        "refresh_token",
        "password",
        "secret",
        "authorization",
        "api_key",
        "private_key",
    }
)

MAX_PAYLOAD_BYTES = 256_000


@dataclass
class JobEnvelope:
    job_id: str
    hub_id: str
    tenant_id: str  # synonym of hub_id
    project_id: str | None
    kind: str
    schema_version: str
    idempotency_key: str | None
    correlation_id: str | None
    created_by: str | None
    requested_capabilities: list[str] = field(default_factory=list)
    payload_ref: str | None = None  # hash / opaque ref — not raw secrets
    state: str = TaskStatus.PENDING.value
    attempt: int = 0
    max_attempts: int = 5
    lease_owner: str | None = None
    lease_until: float | None = None
    fencing_token: int = 0
    next_run_at: float | None = None
    cancel_requested: bool = False
    dead_letter_reason: str | None = None
    created_at: str | None = None
    updated_at: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def redact_payload(payload: dict[str, Any] | None) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, v in (payload or {}).items():
        if str(k).lower() in _REDACT_KEYS or str(k).lower().endswith("_token"):
            out[k] = "[redacted]"
        elif isinstance(v, dict):
            out[k] = redact_payload(v)
        else:
            out[k] = v
    return out


def bound_payload(payload: dict[str, Any] | None) -> dict[str, Any]:
    """Reject oversized payloads; return copy with redaction for storage preview."""
    raw = json.dumps(payload or {}, default=str)
    if len(raw.encode("utf-8")) > MAX_PAYLOAD_BYTES:
        raise ValueError(f"payload_too_large:{len(raw)}>{MAX_PAYLOAD_BYTES}")
    return redact_payload(payload if isinstance(payload, dict) else {})


def payload_ref_for(payload: dict[str, Any] | None) -> str:
    raw = json.dumps(redact_payload(payload), sort_keys=True, default=str)
    return "sha256:" + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]


def public_state(status: str, *, next_run_at: float | None = None, now: float | None = None) -> str:
    """Normalize engine status for UI (scheduled / retrying aliases)."""
    import time

    ts = now if now is not None else time.time()
    if status == TaskStatus.RETRY.value:
        if next_run_at is not None and float(next_run_at) > ts:
            return "scheduled"
        return "retrying"
    if status == TaskStatus.SCHEDULED.value:
        return "scheduled"
    if status == TaskStatus.WAITING_CONFIRMATION.value:
        return "waiting_approval"
    if status == TaskStatus.WAITING_APPROVAL.value:
        return "waiting_approval"
    return status


def diagnostics_for_task(task: Any) -> dict[str, Any]:
    """Actionable operator diagnostics — never silent success on partial failure."""
    cp = dict(getattr(task, "checkpoint", None) or {})
    result = dict(getattr(task, "result", None) or {})
    status = str(getattr(task, "status", "") or "")
    nra = getattr(task, "next_run_at", None)
    pub = public_state(status, next_run_at=nra)
    hints: list[str] = []
    if status == TaskStatus.DEAD_LETTER.value:
        hints.append("Replay via POST /api/v1/tasks/{id}/replay after fixing payload")
    if status == TaskStatus.RUNNING.value:
        lease = getattr(task, "lease_until", None) or cp.get("lease_until")
        hints.append("If stuck: wait lease TTL or run reconciliation")
        if lease:
            hints.append(f"lease_until={lease}")
    if status in {TaskStatus.RETRY.value, TaskStatus.QUEUED.value}:
        hints.append("Ensure Redis/ARQ and outbox dispatcher are healthy")
    if result.get("ok") is False and status == TaskStatus.COMPLETED.value:
        hints.append("INVARIANT_VIOLATION: completed with ok=false — investigate")
    if result.get("ok") is True and status in {
        TaskStatus.FAILED.value,
        TaskStatus.DEAD_LETTER.value,
        TaskStatus.CANCELLED.value,
    }:
        hints.append("Partial failure recorded — do not treat as success")
    return {
        "public_state": pub,
        "engine_status": status,
        "error": result.get("error") or getattr(task, "dead_letter_reason", None),
        "retryable": result.get("retryable"),
        "attempts": int(getattr(task, "attempts", 0) or cp.get("attempts") or 0),
        "max_attempts": int(getattr(task, "max_attempts", 5) or 5),
        "lease_owner": getattr(task, "lease_owner", None) or cp.get("lease_owner"),
        "fencing_token": int(cp.get("fencing_token") or getattr(task, "fencing_token", 0) or 0),
        "correlation_id": cp.get("correlation_id") or getattr(task, "correlation_id", None),
        "payload_ref": cp.get("payload_ref"),
        "handler": cp.get("handler"),
        "hints": hints,
        "cancel_requested": bool(getattr(task, "cancel_requested", False)),
    }


def envelope_from_task(task: Any) -> JobEnvelope:
    cp = dict(getattr(task, "checkpoint", None) or {})
    hub = str(getattr(task, "hub_id", "") or "")
    uid = getattr(task, "user_id", None)
    created = getattr(task, "created_at", None)
    updated = getattr(task, "updated_at", None)
    return JobEnvelope(
        job_id=str(getattr(task, "id", "")),
        hub_id=hub,
        tenant_id=hub,
        project_id=(
            str(getattr(task, "project_id", None) or cp.get("project_id") or "") or None
        ),
        kind=str(getattr(task, "kind", None) or cp.get("kind") or cp.get("handler") or "task"),
        schema_version=str(
            getattr(task, "schema_version", None) or cp.get("schema_version") or JOB_SCHEMA_VERSION
        ),
        idempotency_key=getattr(task, "idempotency_key", None) or cp.get("idempotency_key"),
        correlation_id=getattr(task, "correlation_id", None) or cp.get("correlation_id"),
        created_by=str(uid) if uid else None,
        requested_capabilities=list(cp.get("requested_capabilities") or []),
        payload_ref=cp.get("payload_ref"),
        state=public_state(
            str(getattr(task, "status", "")),
            next_run_at=getattr(task, "next_run_at", None),
        ),
        attempt=int(getattr(task, "attempts", 0) or cp.get("attempts") or 0),
        max_attempts=int(getattr(task, "max_attempts", 5) or 5),
        lease_owner=getattr(task, "lease_owner", None) or cp.get("lease_owner"),
        lease_until=(
            float(getattr(task, "lease_until"))
            if getattr(task, "lease_until", None) is not None
            else (float(cp["lease_until"]) if cp.get("lease_until") is not None else None)
        ),
        fencing_token=int(
            getattr(task, "fencing_token", None) or cp.get("fencing_token") or 0
        ),
        next_run_at=(
            float(getattr(task, "next_run_at"))
            if getattr(task, "next_run_at", None) is not None
            else None
        ),
        cancel_requested=bool(getattr(task, "cancel_requested", False)),
        dead_letter_reason=getattr(task, "dead_letter_reason", None),
        created_at=created.isoformat() if created else None,
        updated_at=updated.isoformat() if updated else None,
    )


def new_correlation_id() -> str:
    return str(uuid.uuid4())
