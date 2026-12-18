"""Unified Incident / Telemetry Event schema."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class TelemetrySource(str, Enum):
    SENTRY = "sentry"
    OTEL = "otel"
    ALERTMANAGER = "alertmanager"
    GITHUB_ACTIONS = "github_actions"
    GITLAB_CI = "gitlab_ci"
    SIMULATION = "simulation"


class IncidentSeverity(str, Enum):
    """Severity from explicit service policy — never from a single error alone."""

    INFO = "info"
    WARNING = "warning"
    MINOR = "minor"
    MAJOR = "major"
    CRITICAL = "critical"


class ActionLevel(str, Enum):
    """Max autonomous remediation tier for env/project policy."""

    L0 = "L0"  # read-only diagnostics
    L1 = "L1"  # reversible allowlisted runbooks
    L2 = "L2"  # isolated code/PR (no merge)
    L3 = "L3"  # merge/deploy with approval
    L4 = "L4"  # destructive / IAM / network / secrets — approval always


class IncidentStatus(str, Enum):
    RECEIVED = "received"
    CORRELATED = "correlated"
    TRIAGED = "triaged"
    AWAITING_APPROVAL = "awaiting_approval"
    REMEDIATING = "remediating"
    VERIFYING = "verifying"
    RESOLVED = "resolved"
    FAILED = "failed"
    CANCELLED = "cancelled"
    DEAD_LETTER = "dead_letter"


@dataclass
class TelemetryEvent:
    source: TelemetrySource
    delivery_id: str
    event_type: str
    service: str
    environment: str  # prod|staging|dev
    project_id: str | None = None
    title: str = ""
    message: str = ""
    fingerprint: str = ""  # correlation key from source
    severity_hint: str | None = None  # hint only — policy decides
    occurred_at: float | None = None
    trace_id: str | None = None
    release: str | None = None
    labels: dict[str, str] = field(default_factory=dict)
    evidence: list[dict[str, Any]] = field(default_factory=list)
    raw_meta: dict[str, Any] = field(default_factory=dict)  # no secrets


@dataclass
class Hypothesis:
    statement: str
    confidence: float  # 0..1
    evidence_ids: list[str]
    impact: str
    next_steps: list[str]

    def to_dict(self) -> dict[str, Any]:
        return {
            "statement": self.statement,
            "confidence": round(self.confidence, 3),
            "evidence_ids": list(self.evidence_ids),
            "impact": self.impact,
            "next_steps": list(self.next_steps),
        }


@dataclass
class IncidentRecord:
    id: str
    hub_id: str
    service: str
    environment: str
    status: IncidentStatus
    severity: IncidentSeverity
    title: str
    correlation_key: str
    timeline: list[dict[str, Any]] = field(default_factory=list)
    evidence: list[dict[str, Any]] = field(default_factory=list)
    hypotheses: list[Hypothesis] = field(default_factory=list)
    allowed_action_level: ActionLevel = ActionLevel.L0
    runbook_id: str | None = None
    runbook_attempts: int = 0
    verification: dict[str, Any] = field(default_factory=dict)
    audit: list[dict[str, Any]] = field(default_factory=list)
    task_id: str | None = None
    kill_switch: bool = False
    meta: dict[str, Any] = field(default_factory=dict)

    def to_public(self) -> dict[str, Any]:
        meta = dict(self.meta or {})
        return {
            "id": self.id,
            "hub_id": self.hub_id,
            "service": self.service,
            "environment": self.environment,
            "status": self.status.value,
            "severity": self.severity.value,
            "title": self.title,
            "correlation_key": self.correlation_key,
            "timeline": self.timeline,
            "evidence": self.evidence,
            "evidence_refs": [e.get("ref") or e.get("id") for e in self.evidence if isinstance(e, dict)],
            "hypotheses": [h.to_dict() for h in self.hypotheses],
            "allowed_action_level": self.allowed_action_level.value,
            "runbook_id": self.runbook_id,
            "runbook_attempts": self.runbook_attempts,
            "verification": self.verification,
            "task_id": self.task_id,
            "kill_switch": self.kill_switch,
            "related_deploys": list(meta.get("related_deploys") or []),
            "affected_projects": list(meta.get("affected_projects") or []),
            "suggested_action": meta.get("suggested_action") or self.runbook_id,
            "final_resolution": meta.get("final_resolution"),
            "audit_len": len(self.audit),
        }
