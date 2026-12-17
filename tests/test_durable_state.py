"""Durable approvals + hub lockdown/abort (memory fallback when Redis down)."""

from __future__ import annotations

import os

os.environ["AIHUB_APPROVALS_MEMORY"] = "1"

from ai_hub_agents.approvals import create_pending, get_pending, reject_pending, take_pending
from ai_hub_core.hub_control import HubControl
from ai_hub_core.redis_store import reset_redis_client


def test_approval_roundtrip_memory_fallback():
    reset_redis_client()
    item = create_pending(
        user_id="u1",
        hub_id="h1",
        tool="ssh_run",
        host="10.0.0.1",
        command="docker rm x",
    )
    assert len(item.id) >= 32
    assert item.payload_digest
    assert get_pending(item.id) is not None
    assert take_pending(item.id, user_id="other") is None
    # other user consumed invalidly → spent; recreate
    item = create_pending(
        user_id="u1",
        hub_id="h1",
        tool="ssh_run",
        host="10.0.0.1",
        command="docker rm x",
    )
    taken = take_pending(item.id, user_id="u1")
    assert taken is not None
    assert get_pending(item.id) is None
    assert take_pending(item.id, user_id="u1") is None  # one-shot


def test_reject_pending():
    reset_redis_client()
    item = create_pending(
        user_id="u1",
        hub_id="h1",
        tool="ssh_run",
        host="10.0.0.1",
        command="systemctl stop x",
    )
    assert reject_pending(item.id, user_id="u1") is True
    assert get_pending(item.id) is None


def test_hub_lockdown_and_abort_flags():
    reset_redis_client()
    ctl = HubControl(hub_id="testhub")
    assert ctl.is_locked(hub_id="testhub") is False
    ctl.lock(user_id="owner1", email="o@ex.com", reason="test", hub_id="testhub")
    assert ctl.is_locked(hub_id="testhub") is True
    ctl.unlock(user_id="owner1", hub_id="testhub")
    assert ctl.is_locked(hub_id="testhub") is False

    req = ctl.start(
        hub_id="testhub",
        user_id="u1",
        email="u@ex.com",
        channel="web",
        kind="chat",
        preview="hi",
    )
    assert ctl.is_aborted(req.id) is False
    out = ctl.abort(req.id)
    assert out["ok"] is True
    assert ctl.is_aborted(req.id) is True
    ctl.finish(req.id)
