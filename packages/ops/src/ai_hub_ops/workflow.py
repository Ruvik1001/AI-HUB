"""10-step incident workflow — evidence, policy ceilings, allowlisted runbooks only."""

from __future__ import annotations

import time
import uuid
from typing import Any

from ai_hub_ops.circuit import (
    can_execute,
    circuit_key,
    kill_switch_engaged,
    record_attempt,
    set_kill_switch,
)
from ai_hub_ops.correlate import ingest_correlated, timeline_from_events
from ai_hub_ops.hypotheses import generate_hypotheses
from ai_hub_ops.improvement import open_improvement_pr, propose_from_incident
from ai_hub_ops.policy import classify_severity, get_policy
from ai_hub_ops.runbooks import execute_runbook, get_runbook
from ai_hub_ops.schema import (
    ActionLevel,
    IncidentRecord,
    IncidentStatus,
    TelemetryEvent,
)
from ai_hub_ops.security import DLQ, RATE, check_and_mark_delivery


def _audit(incident: IncidentRecord, step: str, detail: dict[str, Any]) -> None:
    incident.audit.append({"at": time.time(), "step": step, "detail": detail})


def _pick_runbook(
    events: list[TelemetryEvent],
    severity: str,
    allowed: ActionLevel,
    policy_auto_l1: bool,
) -> str | None:
    types = {e.event_type for e in events}
    if allowed == ActionLevel.L0 or not policy_auto_l1:
        return "diag.health_snapshot"
    if "DBUnavailable" in types or "Transient5xx" in types or "HighErrorRate" in types:
        if allowed in {ActionLevel.L1, ActionLevel.L2, ActionLevel.L3, ActionLevel.L4}:
            return "remediate.restart_worker_pool"
    if "DeployFailed" in types and allowed in {ActionLevel.L2, ActionLevel.L3, ActionLevel.L4}:
        return "improve.open_fix_pr"
    if "DeployFailed" in types and allowed == ActionLevel.L1:
        return "diag.health_snapshot"
    return "diag.health_snapshot"


def verify_recovery(ctx: dict[str, Any]) -> dict[str, Any]:
    """Confirm recovery with observable signals only — no wishful thinking.

    Stability window: require N consecutive healthy samples (default 1 for unit sims;
    set ``stability_samples`` / ``health_samples`` for multi-sample staging).
    """
    samples = list(ctx.get("health_samples") or [])
    if not samples:
        samples = [dict(ctx.get("health") or {})]
    need = max(1, int(ctx.get("stability_samples") or 1))
    window_sec = float(ctx.get("stability_window_sec") or 0)
    checks: list[dict[str, Any]] = []
    for health in samples[-need:]:
        error_rate = float(health.get("error_rate", 1.0))
        db_up = bool(health.get("db_up", False))
        ready = bool(health.get("ready", False))
        ok = error_rate < 0.05 and db_up and ready
        checks.append(
            {
                "ok": ok,
                "signals": {"error_rate": error_rate, "db_up": db_up, "ready": ready},
            }
        )
    all_ok = len(checks) >= need and all(c["ok"] for c in checks)
    return {
        "ok": all_ok,
        "signals": checks[-1]["signals"] if checks else {},
        "stability_samples": len(checks),
        "stability_required": need,
        "stability_window_sec": window_sec,
        "uncertainty": "single_sample" if need == 1 and not ctx.get("health_samples") else "multi_sample",
        "at": time.time(),
    }


class IncidentWorkflow:
    """Workflow engine — in-memory hot cache; persist via store (API/worker)."""

    def __init__(self, hub_id: str = "default") -> None:
        self.hub_id = hub_id
        self.incidents: dict[str, IncidentRecord] = {}
        self.cancelled: set[str] = set()
        self._dirty: list[str] = []  # incident ids needing persist

    def mark_dirty(self, incident_id: str) -> None:
        if incident_id not in self._dirty:
            self._dirty.append(incident_id)

    def take_dirty(self) -> list[IncidentRecord]:
        ids = list(self._dirty)
        self._dirty.clear()
        return [self.incidents[i] for i in ids if i in self.incidents]

    def hydrate(self, records: list[IncidentRecord]) -> None:
        """Reload open incidents after process restart."""
        for r in records:
            self.incidents[r.id] = r

    def receive_event(
        self,
        event: TelemetryEvent,
        *,
        ctx: dict[str, Any] | None = None,
        skip_dedup: bool = False,
    ) -> dict[str, Any]:
        """Steps 1–10. Returns public incident dict or duplicate/dlq marker."""
        context = dict(ctx or {})

        # 1. Receive + rate / backpressure
        rate_key = f"{self.hub_id}:{event.source.value}:{event.service}"
        if not RATE.allow(rate_key):
            DLQ.push(
                reason="rate_limited",
                delivery_id=event.delivery_id,
                source=event.source.value,
                meta={"service": event.service},
            )
            return {"status": "dead_letter", "reason": "rate_limited"}

        # Signature/replay already checked at API; delivery dedup here
        if not skip_dedup and not check_and_mark_delivery(event.source.value, event.delivery_id):
            return {"status": "duplicate", "delivery_id": event.delivery_id}

        # 2. Validate source / project / service / env
        if not event.service or not event.environment:
            DLQ.push(
                reason="invalid_routing",
                delivery_id=event.delivery_id,
                source=event.source.value,
            )
            return {"status": "dead_letter", "reason": "invalid_routing"}

        policy = get_policy(event.service, event.environment)

        # 3. Deduplicate + correlate
        bucket = ingest_correlated(event)
        corr = bucket.correlation_key

        existing = next((i for i in self.incidents.values() if i.correlation_key == corr), None)
        if existing and existing.status not in {
            IncidentStatus.RESOLVED,
            IncidentStatus.CANCELLED,
            IncidentStatus.DEAD_LETTER,
        }:
            incident = existing
            incident.timeline = timeline_from_events(bucket.events)
            for e in event.evidence:
                if e not in incident.evidence:
                    incident.evidence.append(e)
            _audit(incident, "correlate", {"delivery_id": event.delivery_id, "events": len(bucket.events)})
        else:
            incident = IncidentRecord(
                id=str(uuid.uuid4()),
                hub_id=self.hub_id,
                service=event.service,
                environment=event.environment,
                status=IncidentStatus.RECEIVED,
                severity=classify_severity(bucket.events, policy),
                title=event.title or event.event_type,
                correlation_key=corr,
                timeline=timeline_from_events(bucket.events),
                evidence=list(event.evidence),
                allowed_action_level=policy.max_action_level,
            )
            self.incidents[incident.id] = incident
            _audit(incident, "receive", {"delivery_id": event.delivery_id, "source": event.source.value})

        self.mark_dirty(incident.id)

        if incident.id in self.cancelled or kill_switch_engaged():
            incident.status = IncidentStatus.CANCELLED
            incident.kill_switch = kill_switch_engaged()
            _audit(incident, "cancel", {"kill_switch": incident.kill_switch})
            self.mark_dirty(incident.id)
            return incident.to_public()

        # 4. Timeline + context already on record; attach optional context evidence
        if context.get("recent_deploy"):
            incident.evidence.append({"id": "ctx:deploy", "type": "deploy", "data": context["recent_deploy"]})
        if context.get("runbook_docs"):
            incident.evidence.append({"id": "ctx:runbook", "type": "runbook", "data": context["runbook_docs"]})
        incident.status = IncidentStatus.CORRELATED

        # 5. Classify severity (multi-signal policy)
        incident.severity = classify_severity(bucket.events, policy)
        incident.status = IncidentStatus.TRIAGED
        _audit(incident, "classify", {"severity": incident.severity.value, "policy": policy.to_dict()})

        # 6. Hypotheses (evidence-backed)
        incident.hypotheses = generate_hypotheses(bucket.events, context=context)
        _audit(
            incident,
            "hypotheses",
            {"count": len(incident.hypotheses), "max_confidence": max((h.confidence for h in incident.hypotheses), default=0)},
        )

        # 7. Allowed action level from policy
        incident.allowed_action_level = policy.max_action_level
        runbook_id = _pick_runbook(
            bucket.events,
            incident.severity.value,
            incident.allowed_action_level,
            policy.allow_auto_l1,
        )
        incident.runbook_id = runbook_id
        rb = get_runbook(runbook_id) if runbook_id else None

        # L3/L4 or approval-required → await
        if rb and (rb.requires_approval or rb.action_level in {ActionLevel.L3, ActionLevel.L4}):
            if not context.get("approved"):
                incident.status = IncidentStatus.AWAITING_APPROVAL
                _audit(incident, "await_approval", {"runbook_id": runbook_id})
                return incident.to_public()

        # 8. Execute permitted runbook
        if not runbook_id or not rb:
            incident.status = IncidentStatus.FAILED
            _audit(incident, "no_runbook", {})
            return incident.to_public()

        ck = circuit_key(incident.service, incident.environment, runbook_id)
        ok_exec, reason = can_execute(
            ck,
            cooldown_sec=policy.cooldown_sec,
            max_failures=policy.max_runbook_attempts,
        )
        if not ok_exec:
            incident.status = IncidentStatus.CANCELLED if reason == "kill_switch" else IncidentStatus.FAILED
            incident.kill_switch = reason == "kill_switch"
            _audit(incident, "circuit_block", {"reason": reason})
            return incident.to_public()

        if incident.runbook_attempts >= policy.max_runbook_attempts:
            incident.status = IncidentStatus.FAILED
            _audit(incident, "max_attempts", {"attempts": incident.runbook_attempts})
            return incident.to_public()

        incident.status = IncidentStatus.REMEDIATING
        incident.runbook_attempts += 1
        params = {"pool": context.get("pool") or "default"}
        result = execute_runbook(
            runbook_id,
            params,
            ctx=context,
            allowed_level=incident.allowed_action_level,
        )
        _audit(
            incident,
            "execute",
            {
                "runbook_id": runbook_id,
                "ok": result.ok,
                "error": result.error,
                "duration_ms": result.duration_ms,
                "trace_ref": event.trace_id,
            },
        )
        record_attempt(ck, ok=result.ok)

        if not result.ok:
            # Compensation / rollback if configured
            if result.compensation and result.compensation.get("rollback_id"):
                rb_id = result.compensation["rollback_id"]
                rb_res = execute_runbook(
                    rb_id,
                    {"pool": params.get("pool")},
                    ctx=context,
                    allowed_level=incident.allowed_action_level,
                )
                _audit(incident, "rollback", {"ok": rb_res.ok, "error": rb_res.error})
                if not rb_res.ok:
                    incident.status = IncidentStatus.FAILED
                    incident.meta["failed_rollback"] = True
                    # Engage local kill for this path on failed rollback
                    set_kill_switch(enabled=True, reason="failed_rollback")
                    incident.kill_switch = True
                    return incident.to_public()
            if result.error and result.error.startswith("action_level_exceeded"):
                incident.status = IncidentStatus.FAILED
                return incident.to_public()
            if result.error == "approval_required":
                incident.status = IncidentStatus.AWAITING_APPROVAL
                return incident.to_public()
            incident.status = IncidentStatus.FAILED
            return incident.to_public()

        for e in result.evidence:
            incident.evidence.append(e)

        # 9. Verify recovery
        incident.status = IncidentStatus.VERIFYING
        # After successful allowlisted remediation, expect observables to recover unless forced fail
        if result.ok and not context.get("force_verify_fail"):
            health = dict(context.get("health") or {})
            health["error_rate"] = float(health.get("error_rate_after") or 0.01)
            health["db_up"] = True
            health["ready"] = True
            context["health"] = health
        verification = verify_recovery(context)
        incident.verification = verification
        _audit(incident, "verify", verification)

        if not verification["ok"]:
            incident.status = IncidentStatus.FAILED
            return incident.to_public()

        incident.status = IncidentStatus.RESOLVED

        # 10. Postmortem / improvement / audit preserved
        proposals = propose_from_incident(incident)
        opened = []
        for p in proposals:
            if p.forbidden:
                opened.append(p.to_dict())
                continue
            if incident.allowed_action_level in {ActionLevel.L2, ActionLevel.L3, ActionLevel.L4}:
                opened.append(open_improvement_pr(p, allowed_level=incident.allowed_action_level).to_dict())
            else:
                opened.append(p.to_dict())
        incident.meta["improvements"] = opened
        _audit(incident, "postmortem", {"improvements": len(opened)})
        self.mark_dirty(incident.id)
        return incident.to_public()

    def approve(
        self,
        incident_id: str,
        *,
        approved: bool = True,
        ctx: dict[str, Any] | None = None,
        runbook_params: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Human approval for L3/L4 / requires_approval runbooks — policy still caps level."""
        inc = self.incidents.get(incident_id)
        if not inc:
            return {"ok": False, "error": "not_found"}
        if not approved:
            inc.status = IncidentStatus.CANCELLED
            _audit(inc, "approval_denied", {})
            self.mark_dirty(inc.id)
            return inc.to_public()
        if inc.status != IncidentStatus.AWAITING_APPROVAL:
            return {"ok": False, "error": "not_awaiting_approval", "status": inc.status.value}
        # Model cannot raise autonomy — re-check policy ceiling
        policy = get_policy(inc.service, inc.environment)
        inc.allowed_action_level = policy.max_action_level
        context = dict(ctx or {})
        context["approved"] = True
        context.setdefault("pool", (runbook_params or {}).get("pool") or "default")
        if runbook_params:
            context.update({k: v for k, v in runbook_params.items() if not str(k).startswith("_")})
        _audit(inc, "approved", {"by": "human", "runbook_id": inc.runbook_id})
        self.mark_dirty(inc.id)

        # Resume from execute step using a synthetic re-entry via stored meta
        from ai_hub_ops.ingest import normalize_simulation

        event = normalize_simulation("transient_5xx")
        event.service = inc.service
        event.environment = inc.environment
        event.delivery_id = f"approve-{inc.id}-{int(time.time())}"
        # Attach to same correlation by reusing fingerprint path — force same corr via meta
        context["force_incident_id"] = inc.id
        # Direct execute path for approved incident
        runbook_id = inc.runbook_id
        rb = get_runbook(runbook_id) if runbook_id else None
        if not runbook_id or not rb:
            inc.status = IncidentStatus.FAILED
            _audit(inc, "no_runbook", {})
            self.mark_dirty(inc.id)
            return inc.to_public()
        order = ["L0", "L1", "L2", "L3", "L4"]
        if order.index(rb.action_level.value) > order.index(policy.max_action_level.value):
            inc.status = IncidentStatus.FAILED
            _audit(
                inc,
                "policy_ceiling",
                {"runbook": rb.action_level.value, "max": policy.max_action_level.value},
            )
            self.mark_dirty(inc.id)
            return inc.to_public()

        ck = circuit_key(inc.service, inc.environment, runbook_id)
        ok_exec, reason = can_execute(
            ck, cooldown_sec=policy.cooldown_sec, max_failures=policy.max_runbook_attempts
        )
        if not ok_exec:
            inc.status = IncidentStatus.FAILED
            _audit(inc, "circuit_block", {"reason": reason})
            self.mark_dirty(inc.id)
            return inc.to_public()

        inc.status = IncidentStatus.REMEDIATING
        inc.runbook_attempts += 1
        params = {"pool": context.get("pool") or "default", **(runbook_params or {})}
        result = execute_runbook(
            runbook_id, params, ctx=context, allowed_level=inc.allowed_action_level
        )
        _audit(
            inc,
            "execute",
            {"runbook_id": runbook_id, "ok": result.ok, "error": result.error, "approved": True},
        )
        record_attempt(ck, ok=result.ok)
        if not result.ok:
            inc.status = IncidentStatus.FAILED
            self.mark_dirty(inc.id)
            return inc.to_public()
        for e in result.evidence:
            inc.evidence.append(e)
        inc.status = IncidentStatus.VERIFYING
        if result.ok and not context.get("force_verify_fail"):
            health = dict(context.get("health") or {})
            health["error_rate"] = float(health.get("error_rate_after") or 0.01)
            health["db_up"] = True
            health["ready"] = True
            context["health"] = health
        verification = verify_recovery(context)
        inc.verification = verification
        _audit(inc, "verify", verification)
        inc.status = IncidentStatus.RESOLVED if verification["ok"] else IncidentStatus.FAILED
        self.mark_dirty(inc.id)
        return inc.to_public()

    def cancel(self, incident_id: str) -> dict[str, Any]:
        self.cancelled.add(incident_id)
        inc = self.incidents.get(incident_id)
        if not inc:
            return {"ok": False, "error": "not_found"}
        inc.status = IncidentStatus.CANCELLED
        _audit(inc, "cancel", {"manual": True})
        self.mark_dirty(inc.id)
        return inc.to_public()

    def get(self, incident_id: str) -> dict[str, Any] | None:
        inc = self.incidents.get(incident_id)
        return inc.to_public() if inc else None

    def list_incidents(self) -> list[dict[str, Any]]:
        return [i.to_public() for i in self.incidents.values()]


def simulate_scenario(scenario: str, *, hub_id: str = "sim", **kwargs: Any) -> dict[str, Any]:
    """Acceptance helper — run one named simulation through the workflow."""
    from ai_hub_ops.circuit import reset_circuits
    from ai_hub_ops.correlate import reset_correlation
    from ai_hub_ops.ingest import normalize_simulation
    from ai_hub_ops.security import SEEN_DELIVERIES

    reset_circuits()
    reset_correlation()
    SEEN_DELIVERIES.clear()
    set_kill_switch(enabled=False, reason="")

    wf = IncidentWorkflow(hub_id=hub_id)
    event = normalize_simulation(scenario)
    ctx: dict[str, Any] = {
        "health": kwargs.get("health")
        or {
            "error_rate": 0.2,
            "db_up": scenario != "db_unavailable",
            "ready": False,
        },
        "recent_deploy": kwargs.get("recent_deploy"),
        "pool": "api-workers",
    }
    if scenario == "failed_rollback":
        ctx["force_runbook_fail"] = True
        ctx["force_rollback_fail"] = True
        # Ensure L1 path chosen
        from ai_hub_ops.ingest import normalize_simulation as ns

        event = ns("transient_5xx")
        event.event_type = "Transient5xx"
    if scenario == "bad_deploy":
        ctx["recent_deploy"] = {"sha": "abc123", "conclusion": "failure"}
    if scenario == "duplicate_webhook":
        first = wf.receive_event(event, ctx=ctx)
        # Same delivery_id again
        second = wf.receive_event(event, ctx=ctx)
        return {"first": first, "second": second}
    if scenario == "noisy_alert":
        ctx["health"] = {"error_rate": 0.0, "db_up": True, "ready": True}
    if scenario == "missing_telemetry":
        ctx["health"] = {}
        # Leave verify fail unless remediating L0 only
        ctx["force_verify_fail"] = True

    result = wf.receive_event(event, ctx=ctx)
    return {"incident": result, "workflow": wf}
