"""Evidence-backed hypotheses — never invent root cause without signals."""

from __future__ import annotations

from ai_hub_ops.schema import Hypothesis, TelemetryEvent


def generate_hypotheses(
    events: list[TelemetryEvent],
    *,
    context: dict | None = None,
) -> list[Hypothesis]:
    """Rule-based, evidence-id linked. Low confidence when telemetry is missing."""
    ctx = context or {}
    evidence_ids = []
    for ev in events:
        for e in ev.evidence:
            if eid := e.get("id"):
                evidence_ids.append(str(eid))
    if not evidence_ids and events:
        evidence_ids = [f"ev:{e.delivery_id}" for e in events]

    types = {e.event_type for e in events}
    labels = {e.labels.get("scenario") or e.labels.get("kind") for e in events}
    has_deploy = any(e.labels.get("kind") == "deploy" or e.event_type.startswith("Deploy") for e in events)
    has_db = "DBUnavailable" in types
    has_timeout = "DependencyTimeout" in types
    has_5xx = "Transient5xx" in types or "HighErrorRate" in types
    missing = "MissingTelemetry" in types or "missing_telemetry" in labels
    noisy = "NoisyAlert" in types or any(e.fingerprint == "noisy-cpu-spike" for e in events)
    rollback_fail = "RollbackFailed" in types or ctx.get("force_rollback_fail")

    out: list[Hypothesis] = []

    if missing and len(events) <= 1:
        out.append(
            Hypothesis(
                statement="Insufficient telemetry to determine root cause; observability gap suspected.",
                confidence=0.35,
                evidence_ids=evidence_ids[:5],
                impact="Blind spots delay detection; do not run side-effecting remediation.",
                next_steps=[
                    "Verify metrics/logs/traces exporters for the service",
                    "Run L0 health snapshot only",
                    "Do not invent a root cause",
                ],
            )
        )
        return out

    if noisy and not (has_db or has_deploy or has_5xx):
        out.append(
            Hypothesis(
                statement="Noisy or low-signal alert; likely not a customer-impacting incident.",
                confidence=0.55,
                evidence_ids=evidence_ids[:5],
                impact="Alert fatigue if auto-remediated.",
                next_steps=["Suppress/tune alert", "No L1+ actions"],
            )
        )
        return out

    if has_db:
        out.append(
            Hypothesis(
                statement="Database connectivity or availability failure (policy-matched DBUnavailable).",
                confidence=0.72 if len(events) >= 2 else 0.55,
                evidence_ids=evidence_ids[:8],
                impact="Write/read paths failing; elevated error rate likely.",
                next_steps=[
                    "L0: confirm DB health metrics",
                    "Check recent migrations/deploys",
                    "L1 restart only if allowlisted and policy permits; else escalate",
                ],
            )
        )

    if has_deploy:
        out.append(
            Hypothesis(
                statement="Recent deploy failure or bad release correlated with incident window.",
                confidence=0.68 if any(e.release for e in events) else 0.5,
                evidence_ids=evidence_ids[:8],
                impact="Regression may affect prod traffic.",
                next_steps=[
                    "Inspect deploy conclusion and release SHA",
                    "Open L2 fix PR if staging allows",
                    "L3 rollback/deploy requires human approval",
                ],
            )
        )

    if has_timeout:
        out.append(
            Hypothesis(
                statement="Upstream dependency timeout (evidence: DependencyTimeout signal).",
                confidence=0.6,
                evidence_ids=evidence_ids[:6],
                impact="Elevated latency / partial failures.",
                next_steps=["Identify dependency from traces", "Backoff/circuit; avoid infinite retries"],
            )
        )

    if has_5xx and not has_db:
        out.append(
            Hypothesis(
                statement="Transient elevated 5xx / error rate; may self-recover.",
                confidence=0.5,
                evidence_ids=evidence_ids[:6],
                impact="Intermittent user errors.",
                next_steps=["Observe SLO window", "L0 diagnostics", "L1 restart only under policy + cooldown"],
            )
        )

    if rollback_fail:
        out.append(
            Hypothesis(
                statement="Rollback/compensation did not restore health signals.",
                confidence=0.7,
                evidence_ids=evidence_ids[:6],
                impact="Remediation unsafe to retry without human review.",
                next_steps=["Stop auto-remediation", "Engage circuit breaker", "Human approval for next steps"],
            )
        )

    if not out:
        out.append(
            Hypothesis(
                statement="Signals present but no strong causal pattern; root cause unknown.",
                confidence=0.3,
                evidence_ids=evidence_ids[:5],
                impact="Unknown — gather more evidence before remediation.",
                next_steps=["Collect L0 health/logs/traces", "Correlate with deploy timeline", "Do not escalate action level"],
            )
        )

    return out
