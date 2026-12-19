"""Stage 8: Client Device Gateway — pairing, leases, security, failure modes."""

from __future__ import annotations

import time

import pytest
from ai_hub_agents.device_gateway.gateway import ClientDeviceGateway, reset_gateway_for_tests
from ai_hub_agents.device_gateway.handlers import handle_device_inference_chat
from ai_hub_agents.device_gateway.policies import participation_allowed
from ai_hub_agents.device_gateway.security import sanitize_inference_payload, validate_result_shape
from ai_hub_agents.device_gateway.types import ResourcePolicy


@pytest.fixture(autouse=True)
def _fresh_gw():
    reset_gateway_for_tests()
    yield
    reset_gateway_for_tests()


def _pair_runtime(gw: ClientDeviceGateway, *, user="u1", hub="hub", name="pc-a"):
    offer = gw.start_pairing(hub_id=hub, user_id=user, device_name_hint=name)
    out = gw.complete_pairing(
        code=offer["code"],
        device_name=name,
        runtime_version="0.2.0",
        capabilities={"chat": True, "tools": False},
    )
    return out["device"], out["device_token"]


def test_pairing_and_auth():
    gw = reset_gateway_for_tests()
    device, token = _pair_runtime(gw)
    rec = gw.authenticate_device(token)
    assert rec.device_id == device["device_id"]
    assert rec.resource_policy.participate_in_server_tasks is False


def test_default_no_silent_server_participation():
    gw = reset_gateway_for_tests()
    device, token = _pair_runtime(gw)
    rec = gw.authenticate_device(token)
    ok, reason = participation_allowed(rec, project_id="p1", task_type="coding")
    assert ok is False
    assert reason == "participation_disabled"


def test_owner_initiated_chat_skips_server_participation_flag():
    gw = reset_gateway_for_tests()
    device, token = _pair_runtime(gw)
    rec = gw.authenticate_device(token)
    gw.heartbeat(
        rec,
        load={"cpu_fraction": 0.1, "available_ram_mb": 16000, "total_ram_mb": 32000},
        nonce="owner-chat",
    )
    gw.enqueue_inference(
        hub_id="hub",
        user_id="u1",
        payload={
            "messages": [{"role": "user", "content": "hi"}],
            "owner_initiated": True,
        },
        preferred_device_id=device["device_id"],
        task_type="owner_chat",
    )
    offer = gw.claim(rec)
    assert offer is not None
    assert offer["payload"]["tools_forbidden"] is True


def test_cross_user_cannot_claim_foreign_job():
    gw = reset_gateway_for_tests()
    d1, t1 = _pair_runtime(gw, user="owner", name="owner-pc")
    d2, t2 = _pair_runtime(gw, user="other", name="other-pc")
    gw.set_policy(
        d1["device_id"],
        hub_id="hub",
        user_id="owner",
        policy={
            "participate_in_server_tasks": True,
            "allowed_project_ids": ["proj-a"],
        },
    )
    gw.set_policy(
        d2["device_id"],
        hub_id="hub",
        user_id="other",
        policy={
            "participate_in_server_tasks": True,
            "allowed_project_ids": ["proj-a"],
        },
    )
    # Heartbeat both online
    for tok, did in ((t1, d1), (t2, d2)):
        gw.heartbeat(
            gw.authenticate_device(tok),
            load={"cpu_fraction": 0.1, "available_ram_mb": 20000, "total_ram_mb": 32000},
            nonce=f"n-{did['device_id']}",
        )
    gw.enqueue_inference(
        hub_id="hub",
        user_id="owner",
        payload={"messages": [{"role": "user", "content": "hi"}], "project_id": "proj-a"},
        project_id="proj-a",
        task_type="coding",
    )
    # Other user's device must not see owner's job
    other = gw.authenticate_device(t2)
    assert gw.claim(other) is None
    owner = gw.authenticate_device(t1)
    offer = gw.claim(owner)
    assert offer is not None
    assert offer["payload"]["tools_forbidden"] is True
    assert offer["payload"]["shell_forbidden"] is True


def test_assignment_lease_result_no_duplicate():
    gw = reset_gateway_for_tests()
    device, token = _pair_runtime(gw)
    gw.set_policy(
        device["device_id"],
        hub_id="hub",
        user_id="u1",
        policy={"participate_in_server_tasks": True, "allowed_project_ids": ["p"]},
    )
    rec = gw.authenticate_device(token)
    gw.heartbeat(
        rec,
        load={"cpu_fraction": 0.2, "available_ram_mb": 16000, "total_ram_mb": 32000},
        nonce="hb1",
    )
    enq = gw.enqueue_inference(
        hub_id="hub",
        user_id="u1",
        payload={"messages": [{"role": "user", "content": "ping"}], "project_id": "p"},
        project_id="p",
        idempotency_key="job-key-1",
    )
    offer = gw.claim(rec)
    assert offer
    lease_id = offer["lease_id"]
    gw.accept_lease(rec, lease_id)
    gw.lease_heartbeat(rec, lease_id)
    r1 = gw.submit_result(
        rec,
        lease_id=lease_id,
        result={"content": "pong"},
        fencing_token=offer["fencing_token"],
        idempotency_key="res-1",
    )
    assert r1["status"] == "completed"
    r2 = gw.submit_result(
        rec,
        lease_id=lease_id,
        result={"content": "pong-dup"},
        fencing_token=offer["fencing_token"],
        idempotency_key="res-1",
    )
    assert r2.get("duplicate") or r2["result"]["content"] == "pong"
    done = gw.completed(enq["job"]["job_id"])
    assert done and done["result"]["content"] == "pong"


def test_lease_expiration_requeues():
    gw = reset_gateway_for_tests()
    gw.jobs.default_lease_sec = 0.05
    device, token = _pair_runtime(gw)
    gw.set_policy(
        device["device_id"],
        hub_id="hub",
        user_id="u1",
        policy={"participate_in_server_tasks": True, "allowed_project_ids": ["p"]},
    )
    rec = gw.authenticate_device(token)
    gw.heartbeat(
        rec,
        load={"cpu_fraction": 0.1, "available_ram_mb": 8000, "total_ram_mb": 16000},
        nonce="e1",
    )
    gw.enqueue_inference(
        hub_id="hub",
        user_id="u1",
        payload={"messages": [{"role": "user", "content": "x"}], "project_id": "p"},
        project_id="p",
    )
    offer = gw.claim(rec)
    assert offer
    time.sleep(0.08)
    expired = gw.jobs.expire_leases()
    assert expired
    # Job pending again — same device can reclaim
    offer2 = gw.claim(rec)
    assert offer2 is not None
    assert offer2["job_id"] == offer["job_id"]


def test_cancel_and_revoke():
    gw = reset_gateway_for_tests()
    device, token = _pair_runtime(gw)
    gw.set_policy(
        device["device_id"],
        hub_id="hub",
        user_id="u1",
        policy={"participate_in_server_tasks": True, "allowed_project_ids": ["p"]},
    )
    rec = gw.authenticate_device(token)
    gw.heartbeat(
        rec,
        load={"cpu_fraction": 0.1, "available_ram_mb": 8000, "total_ram_mb": 16000},
        nonce="c1",
    )
    enq = gw.enqueue_inference(
        hub_id="hub",
        user_id="u1",
        payload={"messages": [{"role": "user", "content": "x"}], "project_id": "p"},
        project_id="p",
    )
    offer = gw.claim(rec)
    assert offer
    assert gw.cancel(enq["job"]["job_id"], hub_id="hub", user_id="u1")
    with pytest.raises(ValueError, match="cancelled"):
        gw.lease_heartbeat(rec, offer["lease_id"])
    gw.revoke(device["device_id"], hub_id="hub", user_id="u1")
    with pytest.raises(PermissionError):
        gw.authenticate_device(token)


def test_credential_rotation_invalidates_old():
    gw = reset_gateway_for_tests()
    device, token = _pair_runtime(gw)
    rotated = gw.rotate(device["device_id"], hub_id="hub", user_id="u1")
    with pytest.raises(PermissionError):
        gw.authenticate_device(token)
    assert gw.authenticate_device(rotated["device_token"]).device_id == device["device_id"]


def test_stale_version_and_user_busy():
    gw = reset_gateway_for_tests()
    device, token = _pair_runtime(gw)
    gw.set_policy(
        device["device_id"],
        hub_id="hub",
        user_id="u1",
        policy={
            "participate_in_server_tasks": True,
            "allowed_project_ids": ["p"],
            "pause_when_user_busy": True,
            "user_busy_cpu_threshold": 0.5,
        },
    )
    rec = gw.authenticate_device(token)
    rec.min_runtime_version = "9.0.0"
    rec.runtime_version = "0.1.0"
    ok, reason = participation_allowed(rec, project_id="p", task_type="coding")
    assert ok is False and reason == "stale_runtime_version"
    rec.min_runtime_version = "0.1.0"
    rec.runtime_version = "0.2.0"
    rec.last_seen = time.time()
    rec.load = {"cpu_fraction": 0.9}
    ok2, reason2 = participation_allowed(rec, project_id="p", task_type="coding")
    assert ok2 is False and reason2 == "user_busy"


def test_sanitize_strips_tools_and_secrets():
    pol = ResourcePolicy(participate_in_server_tasks=True, allowed_project_ids=["p"])
    safe = sanitize_inference_payload(
        {
            "messages": [{"role": "user", "content": "Bearer sk-secret hello"}],
            "tools": [{"type": "function"}],
            "api_key": "SHOULD_NOT_PASS",
            "project_id": "p",
        },
        policy=pol,
    )
    assert "tools" not in safe
    assert safe["tools_forbidden"] is True
    assert "api_key" not in safe
    assert "sk-secret" not in safe["messages"][0]["content"] or "[redacted]" in safe["messages"][0]["content"]
    ok, _ = validate_result_shape({"content": "ok", "tools_executed": True})
    assert ok is False


def test_replay_nonce_rejected():
    gw = reset_gateway_for_tests()
    device, token = _pair_runtime(gw)
    rec = gw.authenticate_device(token)
    gw.heartbeat(rec, nonce="same")
    with pytest.raises(PermissionError, match="replay"):
        gw.heartbeat(rec, nonce="same")


def test_multi_device_competition():
    gw = reset_gateway_for_tests()
    devices = []
    for i in range(3):
        d, t = _pair_runtime(gw, name=f"pc-{i}")
        gw.set_policy(
            d["device_id"],
            hub_id="hub",
            user_id="u1",
            policy={"participate_in_server_tasks": True, "allowed_project_ids": ["p"]},
        )
        rec = gw.authenticate_device(t)
        gw.heartbeat(
            rec,
            load={
                "cpu_fraction": 0.1,
                "available_ram_mb": 10000 + i * 1000,
                "total_ram_mb": 32000,
            },
            nonce=f"m{i}",
        )
        devices.append((d, t, rec))
    gw.enqueue_inference(
        hub_id="hub",
        user_id="u1",
        payload={"messages": [{"role": "user", "content": "x"}], "project_id": "p"},
        project_id="p",
    )
    # Highest free RAM should be preferred at select time; claim is first pending for any eligible
    claimed = None
    for _d, _t, rec in devices:
        offer = gw.claim(rec)
        if offer:
            claimed = (rec, offer)
            break
    assert claimed is not None
    # Other devices get nothing for same job
    for _d, _t, rec in devices:
        if rec.device_id == claimed[0].device_id:
            continue
        assert gw.claim(rec) is None


@pytest.mark.asyncio
async def test_handler_awaits_then_completes():
    gw = reset_gateway_for_tests()
    device, token = _pair_runtime(gw)
    gw.set_policy(
        device["device_id"],
        hub_id="hub",
        user_id="u1",
        policy={"participate_in_server_tasks": True, "allowed_project_ids": ["p"]},
    )
    rec = gw.authenticate_device(token)
    gw.heartbeat(
        rec,
        load={"cpu_fraction": 0.1, "available_ram_mb": 12000, "total_ram_mb": 32000},
        nonce="h1",
    )
    waiting = await handle_device_inference_chat(
        {
            "hub_id": "hub",
            "user_id": "u1",
            "project_id": "p",
            "task_type": "coding",
            "inference": {"messages": [{"role": "user", "content": "hi"}], "project_id": "p"},
            "idempotency_key": "handler-1",
        }
    )
    assert waiting["error"] == "awaiting_device"
    assert waiting["retryable"] is True
    job_id = waiting["job_id"]
    offer = gw.claim(rec)
    assert offer
    gw.accept_lease(rec, offer["lease_id"])
    gw.submit_result(
        rec,
        lease_id=offer["lease_id"],
        result={"content": "done"},
        fencing_token=offer["fencing_token"],
        idempotency_key="hr-1",
    )
    done = await handle_device_inference_chat(
        {"hub_id": "hub", "user_id": "u1", "device_job_id": job_id}
    )
    assert done["ok"] is True
    assert done["device_result"]["content"] == "done"


def test_fencing_token_mismatch():
    gw = reset_gateway_for_tests()
    device, token = _pair_runtime(gw)
    gw.set_policy(
        device["device_id"],
        hub_id="hub",
        user_id="u1",
        policy={"participate_in_server_tasks": True, "allowed_project_ids": ["p"]},
    )
    rec = gw.authenticate_device(token)
    gw.heartbeat(
        rec,
        load={"cpu_fraction": 0.1, "available_ram_mb": 12000, "total_ram_mb": 32000},
        nonce="f1",
    )
    gw.enqueue_inference(
        hub_id="hub",
        user_id="u1",
        payload={"messages": [{"role": "user", "content": "x"}], "project_id": "p"},
        project_id="p",
    )
    offer = gw.claim(rec)
    assert offer
    with pytest.raises(PermissionError, match="fencing"):
        gw.submit_result(
            rec,
            lease_id=offer["lease_id"],
            result={"content": "x"},
            fencing_token=offer["fencing_token"] + 1,
            idempotency_key="bad-fence",
        )


def test_disconnect_preserves_completed_result():
    """Device going offline after confirmed result must not lose the job outcome."""
    gw = reset_gateway_for_tests()
    device, token = _pair_runtime(gw)
    gw.set_policy(
        device["device_id"],
        hub_id="hub",
        user_id="u1",
        policy={"participate_in_server_tasks": True, "allowed_project_ids": ["p"]},
    )
    rec = gw.authenticate_device(token)
    gw.heartbeat(
        rec,
        load={"cpu_fraction": 0.1, "available_ram_mb": 12000, "total_ram_mb": 32000},
        nonce="d1",
    )
    enq = gw.enqueue_inference(
        hub_id="hub",
        user_id="u1",
        payload={"messages": [{"role": "user", "content": "x"}], "project_id": "p"},
        project_id="p",
    )
    offer = gw.claim(rec)
    gw.accept_lease(rec, offer["lease_id"])
    gw.submit_result(
        rec,
        lease_id=offer["lease_id"],
        result={"content": "saved"},
        fencing_token=offer["fencing_token"],
        idempotency_key="keep-1",
    )
    # Simulate offline: no heartbeat; completed still present
    assert gw.completed(enq["job"]["job_id"])["result"]["content"] == "saved"
