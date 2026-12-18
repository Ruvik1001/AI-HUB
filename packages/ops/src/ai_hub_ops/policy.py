"""Service/environment policy — severity + max ActionLevel (explicit, not model-inferred)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from ai_hub_ops.schema import ActionLevel, IncidentSeverity, TelemetryEvent


@dataclass
class ServicePolicy:
    service: str
    environment: str
    max_action_level: ActionLevel = ActionLevel.L0
    # Map alertname / event_type prefixes → severity (explicit)
    severity_rules: dict[str, IncidentSeverity] = field(default_factory=dict)
    # Require N distinct evidence kinds before elevating above WARNING
    min_signals_for_major: int = 2
    noisy_alert_fingerprints: frozenset[str] = field(default_factory=frozenset)
    allow_auto_l1: bool = False
    cooldown_sec: float = 300.0
    max_runbook_attempts: int = 2
    runbook_timeout_sec: float = 60.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "service": self.service,
            "environment": self.environment,
            "max_action_level": self.max_action_level.value,
            "min_signals_for_major": self.min_signals_for_major,
            "allow_auto_l1": self.allow_auto_l1,
            "cooldown_sec": self.cooldown_sec,
            "max_runbook_attempts": self.max_runbook_attempts,
        }


# Default registry — projects override via Hub config later
DEFAULT_POLICIES: dict[tuple[str, str], ServicePolicy] = {
    ("api", "prod"): ServicePolicy(
        service="api",
        environment="prod",
        max_action_level=ActionLevel.L1,
        allow_auto_l1=True,
        severity_rules={
            "HighErrorRate": IncidentSeverity.MAJOR,
            "DBUnavailable": IncidentSeverity.CRITICAL,
            "DeployFailed": IncidentSeverity.MAJOR,
            "DependencyTimeout": IncidentSeverity.MINOR,
            "Transient5xx": IncidentSeverity.WARNING,
            "NoisyAlert": IncidentSeverity.INFO,
        },
        noisy_alert_fingerprints=frozenset({"noisy-cpu-spike"}),
        min_signals_for_major=2,
    ),
    ("api", "staging"): ServicePolicy(
        service="api",
        environment="staging",
        max_action_level=ActionLevel.L2,
        allow_auto_l1=True,
        severity_rules={
            "HighErrorRate": IncidentSeverity.MINOR,
            "DBUnavailable": IncidentSeverity.MAJOR,
            "DeployFailed": IncidentSeverity.MINOR,
        },
        min_signals_for_major=1,
    ),
    ("*", "*"): ServicePolicy(
        service="*",
        environment="*",
        max_action_level=ActionLevel.L0,
        allow_auto_l1=False,
    ),
}


# Runtime overlays (hub config / tests) — never writable by the model
_POLICY_OVERLAYS: dict[tuple[str, str], ServicePolicy] = {}


def register_policy(policy: ServicePolicy) -> None:
    """Operator/config registration only — not exposed to LLM tools."""
    _POLICY_OVERLAYS[(policy.service, policy.environment)] = policy


def clear_policy_overlays() -> None:
    _POLICY_OVERLAYS.clear()


def get_policy(service: str, environment: str) -> ServicePolicy:
    return (
        _POLICY_OVERLAYS.get((service, environment))
        or DEFAULT_POLICIES.get((service, environment))
        or _POLICY_OVERLAYS.get((service, "*"))
        or DEFAULT_POLICIES.get((service, "*"))
        or DEFAULT_POLICIES[("*", "*")]
    )


def classify_severity(
    events: list[TelemetryEvent],
    policy: ServicePolicy,
) -> IncidentSeverity:
    """Explicit policy rules + multi-signal gate. Never promote from one lone error to CRITICAL."""
    if not events:
        return IncidentSeverity.INFO

    ranked: list[IncidentSeverity] = []
    for ev in events:
        if ev.fingerprint in policy.noisy_alert_fingerprints:
            ranked.append(IncidentSeverity.INFO)
            continue
        key = ev.event_type or (ev.labels.get("alertname") or "")
        if key in policy.severity_rules:
            ranked.append(policy.severity_rules[key])
            continue
        hint = (ev.severity_hint or "").lower()
        if hint in {"critical", "fatal"}:
            ranked.append(IncidentSeverity.MAJOR)  # cap: hint alone ≠ CRITICAL
        elif hint in {"error", "major"}:
            ranked.append(IncidentSeverity.MINOR)
        elif hint in {"warning", "warn"}:
            ranked.append(IncidentSeverity.WARNING)
        else:
            ranked.append(IncidentSeverity.INFO)

    order = [
        IncidentSeverity.INFO,
        IncidentSeverity.WARNING,
        IncidentSeverity.MINOR,
        IncidentSeverity.MAJOR,
        IncidentSeverity.CRITICAL,
    ]
    peak = max(ranked, key=lambda s: order.index(s))

    # Multi-signal gate for MAJOR+
    signal_kinds = {e.source.value for e in events} | {
        (e.labels.get("kind") or e.event_type) for e in events
    }
    if peak in {IncidentSeverity.MAJOR, IncidentSeverity.CRITICAL}:
        if len([k for k in signal_kinds if k]) < policy.min_signals_for_major and len(events) < policy.min_signals_for_major:
            # Downgrade unless policy allows single-signal (staging)
            if policy.min_signals_for_major > 1:
                return IncidentSeverity.WARNING if peak == IncidentSeverity.MAJOR else IncidentSeverity.MAJOR
    # CRITICAL only if policy rule says so AND enough signals
    if peak == IncidentSeverity.CRITICAL and policy.min_signals_for_major > 1 and len(events) < 2:
        return IncidentSeverity.MAJOR
    return peak


# Model cannot modify policy, secrets, or promote autonomy
FORBIDDEN_SELF_CHANGES = frozenset(
    {
        "policy",
        "secrets",
        "system_prompt",
        "security_boundaries",
        "autonomy_level",
        "max_action_level",
        "kill_switch_disable",
        "raise_autonomy_level",
        "modify_service_policy",
        "disable_kill_switch",
        "grant_l4",
        "edit_runbook_allowlist",
    }
)


def assert_improvement_allowed(change_kind: str) -> None:
    if change_kind in FORBIDDEN_SELF_CHANGES:
        raise PermissionError(f"self_improvement_forbidden:{change_kind}")
