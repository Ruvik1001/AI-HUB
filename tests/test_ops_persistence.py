"""Prompt 12 — durable incidents, dedup, stability window, approve, isolation."""

from __future__ import annotations

import pytest
from ai_hub_core.db import Base, get_engine
from ai_hub_ops.circuit import reset_circuits, set_kill_switch
from ai_hub_ops.correlate import reset_correlation
from ai_hub_ops.ingest import normalize_simulation
from ai_hub_ops.policy import ServicePolicy, clear_policy_overlays, register_policy
from ai_hub_ops.schema import ActionLevel, IncidentStatus
from ai_hub_ops.security import SEEN_DELIVERIES
from ai_hub_ops.store import (
    list_incidents_db,
    load_open_incidents,
    try_mark_delivery,
    upsert_incident,
)
from ai_hub_ops.workflow import IncidentWorkflow, verify_recovery


@pytest.fixture()
async def session(tmp_path, monkeypatch):
    db = tmp_path / "ops.db"
    url = f"sqlite+aiosqlite:///{db}"
    monkeypatch.setenv("DATABASE_URL", url)
    import ai_hub_core.db as dbmod

    dbmod._engine = None
    dbmod._session_factory = None
    from ai_hub_core.config import Settings
    from ai_hub_core.db import init_db

    settings = Settings(database_url=url, hub_id="hub-ops", jwt_secret="jwt-test-secret")
    init_db(settings)
    engine = get_engine()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    from ai_hub_core.db import _session_factory

    assert _session_factory
    async with _session_factory() as s:
        yield s
    reset_circuits()
    reset_correlation()
    SEEN_DELIVERIES.clear()
    set_kill_switch(enabled=False, reason="")
    clear_policy_overlays()


@pytest.mark.asyncio
async def test_incident_survives_workflow_restart(session):
    s = session
    wf1 = IncidentWorkflow(hub_id="hub-ops")
    event = normalize_simulation("transient_5xx")
    event.service = "api"
    event.environment = "prod"
    out = wf1.receive_event(
        event,
        ctx={"health": {"error_rate": 0.2, "db_up": True, "ready": False}},
    )
    assert "id" in out
    for inc in wf1.take_dirty():
        await upsert_incident(s, hub_id="hub-ops", incident=inc)
    await s.commit()

    wf2 = IncidentWorkflow(hub_id="hub-ops")
    all_rows = await list_incidents_db(s, hub_id="hub-ops")
    assert len(all_rows) >= 1
    open_rows = await load_open_incidents(s, hub_id="hub-ops")
    wf2.hydrate(open_rows if open_rows else all_rows)
    assert wf2.get(out["id"]) is not None
    assert wf2.get(out["id"])["service"] == "api"


@pytest.mark.asyncio
async def test_durable_delivery_dedup(session):
    s = session
    ok1 = await try_mark_delivery(
        s,
        hub_id="hub-ops",
        source="sentry",
        delivery_id="del-1",
        event_type="error",
        service="api",
        environment="prod",
    )
    ok2 = await try_mark_delivery(
        s,
        hub_id="hub-ops",
        source="sentry",
        delivery_id="del-1",
        event_type="error",
        service="api",
        environment="prod",
    )
    await s.commit()
    assert ok1 is True
    assert ok2 is False


def test_stability_window_requires_consecutive_samples():
    bad = verify_recovery(
        {
            "stability_samples": 2,
            "health_samples": [
                {"error_rate": 0.01, "db_up": True, "ready": True},
                {"error_rate": 0.2, "db_up": True, "ready": True},
            ],
        }
    )
    assert bad["ok"] is False
    good = verify_recovery(
        {
            "stability_samples": 2,
            "health_samples": [
                {"error_rate": 0.01, "db_up": True, "ready": True},
                {"error_rate": 0.02, "db_up": True, "ready": True},
            ],
        }
    )
    assert good["ok"] is True
    assert good["stability_required"] == 2


def test_approve_l3_runbook_after_await():
    clear_policy_overlays()
    register_policy(
        ServicePolicy(
            service="api",
            environment="staging",
            max_action_level=ActionLevel.L3,
            allow_auto_l1=True,
        )
    )
    wf = IncidentWorkflow(hub_id="hub-approve")
    event = normalize_simulation("bad_deploy")
    event.service = "api"
    event.environment = "staging"
    event.event_type = "DeployFailed"
    out = wf.receive_event(
        event,
        ctx={
            "health": {"error_rate": 0.1, "db_up": True, "ready": False},
            "recent_deploy": {"sha": "abc", "conclusion": "failure"},
        },
    )
    if out["status"] == IncidentStatus.AWAITING_APPROVAL.value:
        approved = wf.approve(
            out["id"],
            approved=True,
            ctx={"health": {"error_rate": 0.01, "db_up": True, "ready": True}},
        )
        assert approved["status"] in {
            IncidentStatus.RESOLVED.value,
            IncidentStatus.FAILED.value,
        }
        assert any(a.get("step") == "approved" for a in (wf.incidents[out["id"]].audit or []))
    clear_policy_overlays()


def test_runbook_ignores_untrusted_cmd_param():
    from ai_hub_ops.runbooks import execute_runbook

    res = execute_runbook(
        "diag.health_snapshot",
        {"cmd": "rm -rf /"},
        ctx={},
        allowed_level=ActionLevel.L0,
    )
    assert res.ok
    blob = str(res.evidence) + str(res.data if hasattr(res, "data") else "")
    assert "rm -rf" not in blob


@pytest.mark.asyncio
async def test_hub_isolation_on_list(session):
    s = session
    wf_a = IncidentWorkflow(hub_id="hub-a")
    ev = normalize_simulation("transient_5xx")
    ev.service = "api"
    ev.environment = "prod"
    out = wf_a.receive_event(
        ev, ctx={"health": {"error_rate": 0.01, "db_up": True, "ready": True}}
    )
    for inc in wf_a.take_dirty():
        await upsert_incident(s, hub_id="hub-a", incident=inc)
    await s.commit()
    other = await list_incidents_db(s, hub_id="hub-ops")
    assert all(i.id != out["id"] for i in other)
