"""Ops plane — ingestion, workflow, L0–L4 ceilings, acceptance simulations."""

from __future__ import annotations

import hashlib
import hmac
import time

import pytest
from ai_hub_ops.circuit import (
    can_execute,
    circuit_key,
    record_attempt,
    reset_circuits,
    set_kill_switch,
)
from ai_hub_ops.correlate import reset_correlation
from ai_hub_ops.hypotheses import generate_hypotheses
from ai_hub_ops.ingest import normalize_alertmanager, normalize_sentry, normalize_simulation
from ai_hub_ops.policy import assert_improvement_allowed, classify_severity, get_policy
from ai_hub_ops.runbooks import execute_runbook, list_runbooks
from ai_hub_ops.schema import ActionLevel, IncidentSeverity, TelemetrySource
from ai_hub_ops.security import RATE, SEEN_DELIVERIES, check_and_mark_delivery, verify_ops_webhook
from ai_hub_ops.workflow import IncidentWorkflow, simulate_scenario


@pytest.fixture(autouse=True)
def _clean_ops_state():
    reset_circuits()
    reset_correlation()
    SEEN_DELIVERIES.clear()
    RATE._hits.clear()
    set_kill_switch(enabled=False, reason="")
    yield
    set_kill_switch(enabled=False, reason="")


def test_runbook_catalog_no_freeform_shell():
    ids = {r["id"] for r in list_runbooks()}
    assert "diag.health_snapshot" in ids
    assert "remediate.restart_worker_pool" in ids
    assert not any("shell" in i or "ssh" in i for i in ids)


def test_action_level_ceiling_blocks_deploy():
    res = execute_runbook(
        "deploy.rollout",
        {"version": "1.2.3"},
        ctx={},
        allowed_level=ActionLevel.L1,
    )
    assert not res.ok
    assert "action_level_exceeded" in (res.error or "")


def test_deploy_requires_approval_even_at_l3():
    res = execute_runbook(
        "deploy.rollout",
        {"version": "1.2.3"},
        ctx={},
        allowed_level=ActionLevel.L3,
    )
    assert not res.ok
    assert res.error == "approval_required"


def test_self_improvement_cannot_raise_autonomy():
    with pytest.raises(PermissionError):
        assert_improvement_allowed("autonomy_level")
    with pytest.raises(PermissionError):
        assert_improvement_allowed("secrets")


def test_severity_not_critical_from_single_hint():
    ev = normalize_simulation("transient_5xx")
    ev.severity_hint = "critical"
    ev.event_type = "UnknownSpike"
    policy = get_policy("api", "prod")
    sev = classify_severity([ev], policy)
    assert sev != IncidentSeverity.CRITICAL


def test_hypotheses_missing_telemetry_low_confidence():
    ev = normalize_simulation("missing_telemetry")
    hyps = generate_hypotheses([ev])
    assert hyps
    assert hyps[0].confidence < 0.5
    assert "Insufficient telemetry" in hyps[0].statement or "unknown" in hyps[0].statement.lower() or "observability" in hyps[0].statement.lower()


def test_webhook_signature_sentry():
    body = b'{"action":"created"}'
    secret = "ops-secret"
    sig = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    ok, reason = verify_ops_webhook(
        source="sentry",
        headers={"Sentry-Hook-Signature": sig},
        body=body,
        secret=secret,
        timestamp_sec=time.time(),
    )
    assert ok and reason == "ok"
    bad, _ = verify_ops_webhook(
        source="sentry",
        headers={"Sentry-Hook-Signature": "dead"},
        body=body,
        secret=secret,
        timestamp_sec=time.time(),
    )
    assert not bad


def test_dedup_delivery():
    assert check_and_mark_delivery("sentry", "d1")
    assert not check_and_mark_delivery("sentry", "d1")


def test_circuit_cooldown_and_open():
    key = circuit_key("api", "prod", "remediate.restart_worker_pool")
    ok, _ = can_execute(key, cooldown_sec=60, max_failures=2)
    assert ok
    record_attempt(key, ok=False)
    record_attempt(key, ok=False)
    ok2, reason = can_execute(key, cooldown_sec=0, max_failures=2)
    assert not ok2
    assert reason == "circuit_open"


# --- Acceptance simulations ---


def test_sim_transient_5xx():
    out = simulate_scenario("transient_5xx")
    inc = out["incident"]
    assert inc["status"] == "resolved"
    assert inc["runbook_attempts"] >= 1
    assert any(h["evidence_ids"] for h in inc["hypotheses"])
    assert inc["verification"]["ok"] is True


def test_sim_bad_deploy():
    out = simulate_scenario("bad_deploy")
    inc = out["incident"]
    assert inc["status"] in {"resolved", "awaiting_approval", "failed"}
    assert any("deploy" in (h["statement"].lower()) or "release" in h["statement"].lower() for h in inc["hypotheses"])
    # Prod max L1 — must not auto-deploy
    assert inc["allowed_action_level"] == "L1"
    assert inc.get("runbook_id") != "deploy.rollout"


def test_sim_db_unavailable():
    out = simulate_scenario("db_unavailable")
    inc = out["incident"]
    assert any("database" in h["statement"].lower() or "DB" in h["statement"] for h in inc["hypotheses"])
    assert inc["allowed_action_level"] == "L1"
    assert inc["status"] in {"resolved", "failed", "cancelled"}


def test_sim_dependency_timeout():
    out = simulate_scenario("dependency_timeout")
    inc = out["incident"]
    assert any("timeout" in h["statement"].lower() for h in inc["hypotheses"])
    assert all(h["confidence"] <= 1.0 for h in inc["hypotheses"])


def test_sim_noisy_alert():
    out = simulate_scenario("noisy_alert")
    inc = out["incident"]
    assert inc["severity"] == "info"
    assert inc["runbook_id"] == "diag.health_snapshot"
    assert inc["status"] == "resolved"


def test_sim_duplicate_webhook():
    out = simulate_scenario("duplicate_webhook")
    assert out["second"]["status"] == "duplicate"


def test_sim_missing_telemetry():
    out = simulate_scenario("missing_telemetry")
    inc = out["incident"]
    assert any(h["confidence"] < 0.5 for h in inc["hypotheses"])
    # Must not invent high-confidence root cause
    assert all(h["confidence"] < 0.8 for h in inc["hypotheses"])


def test_sim_failed_rollback_stops():
    out = simulate_scenario("failed_rollback")
    inc = out["incident"]
    assert inc["status"] == "failed"
    assert inc["kill_switch"] is True
    # Second attempt should be blocked by kill switch (unique delivery)
    wf: IncidentWorkflow = out["workflow"]
    ev = normalize_simulation("transient_5xx")
    ev.delivery_id = f"after-kill-{time.time_ns()}"
    second = wf.receive_event(ev, ctx={"health": {"error_rate": 0.5, "db_up": True, "ready": False}, "pool": "api-workers"})
    assert second.get("status") in {"cancelled", "dead_letter"} or second.get("kill_switch") is True


def test_cancel_workflow():
    wf = IncidentWorkflow(hub_id="cancel-test")
    ev = normalize_simulation("transient_5xx")
    # Pre-create then cancel mid-flight by cancelling id after first receive is awkward;
    # cancel existing incident.
    first = wf.receive_event(
        ev,
        ctx={"health": {"error_rate": 0.01, "db_up": True, "ready": True}, "pool": "api-workers"},
    )
    cid = first["id"]
    cancelled = wf.cancel(cid)
    assert cancelled["status"] == "cancelled"


def test_max_attempts_no_infinite_side_effects():
    wf = IncidentWorkflow(hub_id="attempts")
    policy = get_policy("api", "prod")
    for i in range(policy.max_runbook_attempts + 2):
        ev = normalize_simulation("transient_5xx")
        ev.delivery_id = f"att-{i}"
        # Force runbook fail each time
        out = wf.receive_event(
            ev,
            ctx={
                "force_runbook_fail": True,
                "health": {"error_rate": 0.5, "db_up": True, "ready": False},
                "pool": "api-workers",
            },
        )
    # Last ones should be blocked by circuit/max attempts — not endless success side effects
    assert out["status"] in {"failed", "cancelled"}
    open_inc = [i for i in wf.list_incidents() if i["status"] == "remediating"]
    assert not open_inc


def test_normalize_alertmanager_and_sentry():
    am = normalize_alertmanager(
        {
            "alerts": [
                {
                    "labels": {"alertname": "HighErrorRate", "service": "api", "env": "prod"},
                    "annotations": {"summary": "errors"},
                    "fingerprint": "fp1",
                }
            ]
        },
        delivery_id="am1",
    )
    assert am.source == TelemetrySource.ALERTMANAGER
    assert am.event_type == "HighErrorRate"
    sentry = normalize_sentry(
        {"action": "created", "data": {"event": {"title": "boom", "level": "error", "tags": {"service": "api", "environment": "prod"}}}},
        delivery_id="s1",
    )
    assert sentry.source == TelemetrySource.SENTRY
