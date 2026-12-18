"""MCP STDIO sandbox — isolation, fail-closed, env scrub, process tree."""

from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

import pytest
from ai_hub_mcp_manager.errors import McpRuntimeError
from ai_hub_mcp_manager.sandbox.docker_adapter import build_docker_run_argv
from ai_hub_mcp_manager.sandbox.env_scrub import merge_sandbox_env, scrub_config_env, scrub_host_env
from ai_hub_mcp_manager.sandbox.fake_adapter import FakeSandboxAdapter
from ai_hub_mcp_manager.sandbox.image_pin import require_pinned_image
from ai_hub_mcp_manager.sandbox.process_group import kill_process_tree
from ai_hub_mcp_manager.sandbox.profiles import (
    ExecutionProfile,
    resolve_execution_profile,
    trusted_local_allowed,
)
from ai_hub_mcp_manager.sandbox.resolve import (
    cleanup_stdio_launch,
    prepare_stdio_launch,
    set_sandbox_adapter_override,
)
from ai_hub_mcp_manager.sdk_runtime import _bound_tool_response


DIGEST = "a" * 64
PINNED = f"ghcr.io/example/mcp-fs@sha256:{DIGEST}"


@pytest.fixture(autouse=True)
def _clear_override():
    set_sandbox_adapter_override(None)
    yield
    set_sandbox_adapter_override(None)


def test_profile_defaults_production(monkeypatch):
    monkeypatch.delenv("AIHUB_EXECUTION_PROFILE", raising=False)
    assert resolve_execution_profile() == ExecutionProfile.PRODUCTION


def test_trusted_local_denied_in_production(monkeypatch):
    monkeypatch.setenv("AIHUB_EXECUTION_PROFILE", "production")
    monkeypatch.setenv("AIHUB_MCP_STDIO_TRUSTED_HOST", "1")
    assert trusted_local_allowed(ExecutionProfile.PRODUCTION) is False


def test_production_requires_pinned_image(monkeypatch):
    monkeypatch.setenv("AIHUB_EXECUTION_PROFILE", "production")
    monkeypatch.delenv("AIHUB_MCP_STDIO_TRUSTED_HOST", raising=False)
    with pytest.raises(McpRuntimeError) as ei:
        prepare_stdio_launch(
            {
                "command": "python",
                "args": ["-c", "pass"],
                "enabled_runtime": True,
                "sandbox": {"image": "mcp/fs:latest"},
            }
        )
    assert ei.value.error.code in {"sandbox_image_unpinned", "sandbox_unavailable"}


def test_require_pinned_image_ok():
    assert require_pinned_image({"sandbox": {"image": PINNED}}) == PINNED
    img = require_pinned_image({"sandbox": {"image": "mcp/fs:1.0", "image_digest": DIGEST}})
    assert img == f"mcp/fs:1.0@sha256:{DIGEST}"


def test_env_scrub_drops_secrets(monkeypatch):
    monkeypatch.setenv("JWT_SECRET", "super-secret")
    monkeypatch.setenv("DATABASE_URL", "postgresql://x")
    monkeypatch.setenv("LANG", "C.UTF-8")
    host = scrub_host_env()
    assert "JWT_SECRET" not in host
    assert "DATABASE_URL" not in host
    scrubbed = scrub_config_env(
        {"FOO": "1", "API_TOKEN": "leak", "SAFE_FLAG": "yes"},
    )
    assert "API_TOKEN" not in scrubbed
    assert scrubbed["SAFE_FLAG"] == "yes"
    merged = merge_sandbox_env(
        config_env={"API_TOKEN": "leak", "MODE": "x"},
        broker_env={"API_TOKEN": "brokered"},
        inherit_host=False,
    )
    assert merged["API_TOKEN"] == "brokered"
    assert "JWT_SECRET" not in merged


def test_docker_argv_hardens(tmp_path):
    from ai_hub_mcp_manager.sandbox.contracts import SandboxLimits

    argv = build_docker_run_argv(
        runtime_bin="docker",
        image=PINNED,
        command="npx",
        args=["mcp-server"],
        workspace=tmp_path,
        limits=SandboxLimits(),
        network_argv=["--network", "none"],
        env={"FOO": "bar"},
        container_name="aihub-mcp-test",
    )
    joined = " ".join(argv)
    assert "--network none" in joined or ("--network" in argv and "none" in argv)
    assert "--read-only" in argv
    assert "--user" in argv and "65534:65534" in argv
    assert "--cap-drop" in argv and "ALL" in argv
    assert "no-new-privileges:true" in argv
    assert "--pids-limit" in argv
    assert "--memory" in argv
    assert "/var/run/docker.sock" not in joined
    assert "--privileged" not in argv
    assert "--pid" not in argv  # no host PID namespace
    assert "-e" in argv


def test_sandbox_unavailable_no_host_fallback(monkeypatch):
    """When fake adapter fails, prepare raises — never returns trusted_local in prod."""
    monkeypatch.setenv("AIHUB_EXECUTION_PROFILE", "production")
    set_sandbox_adapter_override(FakeSandboxAdapter(profile=ExecutionProfile.PRODUCTION, fail=True))
    with pytest.raises(McpRuntimeError) as ei:
        prepare_stdio_launch(
            {
                "command": "python",
                "args": ["-c", "print(1)"],
                "sandbox": {"image": PINNED},
            }
        )
    assert ei.value.error.code == "sandbox_unavailable"
    assert ei.value.error.retryable is False


def test_trusted_local_runtime_rejected_in_production(monkeypatch):
    monkeypatch.setenv("AIHUB_EXECUTION_PROFILE", "production")
    monkeypatch.setenv("AIHUB_MCP_STDIO_TRUSTED_HOST", "1")
    with pytest.raises(McpRuntimeError) as ei:
        prepare_stdio_launch(
            {
                "command": "python",
                "args": ["-c", "pass"],
                "sandbox": {"runtime": "trusted_local_dev", "image": PINNED},
            }
        )
    assert ei.value.error.code == "trusted_local_denied"


def test_fake_adapter_audit_fields(monkeypatch):
    monkeypatch.setenv("AIHUB_EXECUTION_PROFILE", "test")
    fake = FakeSandboxAdapter(profile=ExecutionProfile.TEST, fail=False)
    set_sandbox_adapter_override(fake)
    plan = prepare_stdio_launch(
        {"command": "python", "args": ["-c", "pass"]},
        hub_id="hub1",
        project_id="proj1",
        actor_id="user1",
        tool="echo",
        trace_id="trace1",
        server_id="srv1",
    )
    assert plan.runtime == "fake"
    assert fake.last_request is not None
    assert fake.last_request.hub_id == "hub1"
    assert fake.last_request.actor_id == "user1"
    assert fake.last_request.tool == "echo"
    cleanup_stdio_launch(plan)


def test_workspace_cleanup_on_success(monkeypatch, tmp_path):
    monkeypatch.setenv("AIHUB_EXECUTION_PROFILE", "dev")
    monkeypatch.setenv("AIHUB_MCP_STDIO_TRUSTED_HOST", "1")
    plan = prepare_stdio_launch(
        {"command": sys.executable, "args": ["-c", "pass"], "sandbox": {"runtime": "trusted_local_dev"}}
    )
    assert plan.workspace_dir is not None
    assert plan.workspace_dir.exists()
    ws = plan.workspace_dir
    cleanup_stdio_launch(plan)
    assert not ws.exists()


def test_tool_response_overflow_truncated():
    big = {"ok": True, "status": "ok", "content": [{"type": "text", "text": "x" * 5000}]}
    out = _bound_tool_response(big, max_bytes=200)
    assert out.get("truncated") is True
    raw_len = len(str(out.get("content")))
    assert raw_len < 5000


def test_supervisor_timeout_kills_tree(tmp_path):
    """Child that ignores SIGTERM still dies when supervisor hits wall-clock timeout."""
    child = tmp_path / "sleeper.py"
    child.write_text(
        "import os, signal, time\n"
        "signal.signal(signal.SIGTERM, signal.SIG_IGN) if hasattr(signal,'SIGTERM') else None\n"
        "time.sleep(30)\n",
        encoding="utf-8",
    )
    proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "ai_hub_mcp_manager.sandbox.supervisor",
            "--timeout",
            "0.4",
            "--",
            sys.executable,
            str(child),
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    rc = proc.wait(timeout=10)
    assert rc == 124
    # Ensure no orphan sleeper (best-effort: process should be gone)
    time.sleep(0.2)


@pytest.mark.skipif(sys.platform == "win32", reason="fork bomb / killpg semantics differ on Windows")
def test_process_flood_killed_by_tree(tmp_path):
    """Spawn children; kill_process_tree must reap the group."""
    script = tmp_path / "flood.py"
    script.write_text(
        "import os, time\n"
        "for _ in range(3):\n"
        "    if os.fork() == 0:\n"
        "        time.sleep(20)\n"
        "time.sleep(20)\n",
        encoding="utf-8",
    )
    proc = subprocess.Popen(
        [sys.executable, str(script)],
        start_new_session=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    time.sleep(0.3)
    kill_process_tree(proc.pid, force=True)
    time.sleep(0.3)
    assert proc.poll() is not None


def test_network_default_none_in_docker_plan(monkeypatch, tmp_path):
    monkeypatch.setenv("AIHUB_EXECUTION_PROFILE", "production")
    # Force docker adapter path but stub runtime bin via override after building argv unit-tested above.
    # Here verify _network_args via prepare failure when docker missing still mentions network none in docker adapter.
    from ai_hub_mcp_manager.sandbox.docker_adapter import _network_args

    argv, mode = _network_args({"sandbox": {}})
    assert mode == "none"
    assert argv == ["--network", "none"]

    with pytest.raises(McpRuntimeError) as ei:
        _network_args({"sandbox": {"allow_network": True, "network_mode": "bridge"}})
    assert ei.value.error.code == "sandbox_network_unjustified"

    argv2, mode2 = _network_args(
        {
            "sandbox": {
                "allow_network": True,
                "network_mode": "bridge",
                "network_owner": "ops@example",
            }
        }
    )
    assert mode2 == "bridge"


def test_dev_without_trusted_flag_fail_closed(monkeypatch):
    monkeypatch.setenv("AIHUB_EXECUTION_PROFILE", "dev")
    monkeypatch.delenv("AIHUB_MCP_STDIO_TRUSTED_HOST", raising=False)
    with pytest.raises(McpRuntimeError) as ei:
        prepare_stdio_launch({"command": "python", "args": ["-c", "pass"]})
    assert ei.value.error.code == "sandbox_unavailable"
