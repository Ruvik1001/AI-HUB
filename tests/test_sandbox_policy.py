"""Sandbox hardening flags — unit-level policy verification."""

from __future__ import annotations

from ai_hub_agents.sandbox import policy_from_env, run_in_sandbox


def test_sandbox_disabled_by_default(monkeypatch):
    monkeypatch.delenv("AIHUB_SANDBOX_ENABLED", raising=False)
    out = run_in_sandbox(["python", "-c", "print(1)"])
    assert out["ok"] is False
    assert out["error"] == "sandbox_disabled"
    pol = out["policy"]
    assert pol["read_only_root"] is True
    assert pol["no_new_privileges"] is True
    assert pol["cap_drop_all"] is True
    assert pol["network"] == "none"
    assert pol["pids_limit"] == 128


def test_forbidden_secret_mount(monkeypatch):
    monkeypatch.setenv("AIHUB_SANDBOX_ENABLED", "1")
    out = run_in_sandbox(["true"], mount_worktree="/etc")
    assert out["ok"] is False
    assert out["error"] in {"forbidden_mount", "docker_sdk_not_installed"}


def test_policy_from_env_limits(monkeypatch):
    monkeypatch.setenv("AIHUB_SANDBOX_ENABLED", "1")
    monkeypatch.setenv("AIHUB_SANDBOX_MEMORY_MB", "256")
    monkeypatch.setenv("AIHUB_SANDBOX_CPUS", "0.5")
    monkeypatch.setenv("AIHUB_SANDBOX_PIDS", "64")
    pol = policy_from_env()
    assert pol.enabled is True
    assert pol.memory_mb == 256
    assert pol.cpus == 0.5
    assert pol.pids_limit == 64
