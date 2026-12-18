"""SSH host-key policy and fail-closed approvals."""

from __future__ import annotations

import pytest
from ai_hub_agents.approvals import ApprovalStoreUnavailable, create_pending
from ai_hub_agents.op_categories import OpCategory, classify_command, requires_approval
from ai_hub_agents.ssh_tool import execute_tool_call, ssh_run
from ai_hub_core.redis_store import reset_redis_client


def test_classify_categories():
    assert classify_command("docker ps -a") == OpCategory.READ_ONLY
    assert classify_command("docker rm -f x") == OpCategory.DESTRUCTIVE
    assert requires_approval(OpCategory.DESTRUCTIVE)
    assert classify_command("rm -rf / ") == OpCategory.BANNED


def test_root_disabled_by_default(monkeypatch):
    monkeypatch.delenv("SSH_ALLOW_ROOT", raising=False)
    monkeypatch.setenv("SSH_DEFAULT_USER", "root")
    monkeypatch.setenv("SSH_ALLOWLIST", "127.0.0.1")
    monkeypatch.setenv("SSH_STRICT_HOST_KEY", "1")
    out = ssh_run(host="127.0.0.1", command="true", user="root")
    assert out["ok"] is False
    assert "root is disabled" in out["error"]


def test_fail_closed_approval_without_redis(monkeypatch):
    monkeypatch.delenv("AIHUB_APPROVALS_MEMORY", raising=False)
    monkeypatch.setenv("REDIS_URL", "redis://127.0.0.1:1/0")
    reset_redis_client()
    with pytest.raises(ApprovalStoreUnavailable):
        create_pending(
            user_id="u",
            hub_id="h",
            tool="ssh_run",
            host="127.0.0.1",
            command="docker rm x",
            require_durable=True,
        )


def test_freeform_ssh_disabled_by_default(monkeypatch):
    monkeypatch.delenv("AIHUB_SSH_FREEFORM", raising=False)
    monkeypatch.setenv("SSH_ALLOWLIST", "127.0.0.1")
    out = execute_tool_call(
        "ssh_run",
        {"host": "127.0.0.1", "command": "docker ps"},
        user_id="u1",
        hub_id="h1",
        role="owner",
        operator_mode=True,
    )
    assert out["ok"] is False
    assert out.get("error") == "freeform_ssh_disabled"


def test_structured_ssh_specs_exposed():
    from ai_hub_agents.ssh_tool import SSH_TOOL_SPECS, STRUCTURED_SSH_OPS

    names = {s["function"]["name"] for s in SSH_TOOL_SPECS}
    assert "ssh_uptime" in names
    assert "ssh_free" in names
    assert "ssh_run" in names
    assert set(STRUCTURED_SSH_OPS).issubset(names)
    # Single-arg ops must be real tuples (not bare strings).
    assert STRUCTURED_SSH_OPS["ssh_uptime"] == ("uptime",)
    assert isinstance(STRUCTURED_SSH_OPS["ssh_uptime"], tuple)


def test_owner_operator_bypasses_allowlist(monkeypatch):
    monkeypatch.setenv("SSH_ALLOWLIST", "127.0.0.1")
    monkeypatch.setenv("SSH_STRICT_HOST_KEY", "0")
    monkeypatch.delenv("SSH_ALLOW_ROOT", raising=False)
    monkeypatch.setenv("SSH_DEFAULT_USER", "aihub")
    out = execute_tool_call(
        "ssh_uptime",
        {"host": "203.0.113.9"},
        user_id="u1",
        hub_id="h1",
        role="owner",
        operator_mode=True,
    )
    assert "SSH_ALLOWLIST" not in (out.get("error") or "")


def test_admin_cannot_bypass_allowlist(monkeypatch):
    monkeypatch.setenv("SSH_ALLOWLIST", "127.0.0.1")
    out = execute_tool_call(
        "ssh_uptime",
        {"host": "203.0.113.9"},
        user_id="u1",
        hub_id="h1",
        role="admin",
        operator_mode=True,
    )
    assert out["ok"] is False
    assert "SSH_ALLOWLIST" in (out.get("error") or "")


def test_owner_without_operator_cannot_bypass_allowlist(monkeypatch):
    monkeypatch.setenv("SSH_ALLOWLIST", "127.0.0.1")
    out = execute_tool_call(
        "ssh_uptime",
        {"host": "203.0.113.9"},
        user_id="u1",
        hub_id="h1",
        role="owner",
        operator_mode=False,
    )
    assert out["ok"] is False
    assert "SSH_ALLOWLIST" in (out.get("error") or "")


def test_execute_dangerous_refuses_without_store(monkeypatch):
    monkeypatch.setenv("AIHUB_SSH_FREEFORM", "1")
    monkeypatch.delenv("AIHUB_APPROVALS_MEMORY", raising=False)
    monkeypatch.setenv("REDIS_URL", "redis://127.0.0.1:1/0")
    monkeypatch.setenv("SSH_ALLOWLIST", "127.0.0.1")
    reset_redis_client()
    out = execute_tool_call(
        "ssh_run",
        {"host": "127.0.0.1", "command": "docker rm -f x"},
        user_id="u1",
        hub_id="h1",
        role="owner",
        operator_mode=True,
    )
    assert out["ok"] is False
    assert "unavailable" in (out.get("error") or "").lower() or "Durable" in (out.get("error") or "")


def test_production_blocks_disabled_strict_host_key(monkeypatch):
    monkeypatch.setenv("AIHUB_ENV", "production")
    monkeypatch.setenv("SSH_STRICT_HOST_KEY", "0")
    monkeypatch.delenv("AIHUB_UNSAFE_OPERATOR", raising=False)
    from ai_hub_core.env_safety import assert_ssh_production_safe

    viol = assert_ssh_production_safe()
    assert any("SSH_STRICT_HOST_KEY" in v for v in viol)


def test_production_blocks_freeform_without_unsafe(monkeypatch):
    monkeypatch.setenv("AIHUB_ENV", "production")
    monkeypatch.setenv("SSH_STRICT_HOST_KEY", "1")
    monkeypatch.setenv("AIHUB_SSH_FREEFORM", "1")
    monkeypatch.delenv("AIHUB_UNSAFE_OPERATOR", raising=False)
    from ai_hub_core.env_safety import assert_ssh_production_safe

    viol = assert_ssh_production_safe()
    assert any("AIHUB_SSH_FREEFORM" in v for v in viol)
