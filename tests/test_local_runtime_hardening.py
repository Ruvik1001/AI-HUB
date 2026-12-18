"""Stage 10 — security, isolation, privilege, diagnostics, fault injection."""

from __future__ import annotations

import asyncio
import socket

import httpx
import pytest
from ai_hub_local_runtime.adapters.fixture import FixtureAdapter
from ai_hub_local_runtime.api.app import create_app
from ai_hub_local_runtime.auth import mint_token
from ai_hub_local_runtime.config import RuntimeConfig
from ai_hub_local_runtime.hardening.diagnostics import build_diagnostics_report
from ai_hub_local_runtime.hardening.isolation import (
    IsolationError,
    IsolationLimits,
    RequestGate,
    validate_chat_input,
)
from ai_hub_local_runtime.hardening.metrics import get_metrics, reset_metrics_for_tests
from ai_hub_local_runtime.hardening.privilege import (
    PrivilegeError,
    assert_no_runtime_tool_execution,
)
from ai_hub_local_runtime.hardening.safe_log import redact_value, safe_extra
from ai_hub_local_runtime.process_manager import ProcessManager, ProcessPolicyError
from ai_hub_local_runtime.residency import ResidencyManager

pytestmark = pytest.mark.local_runtime


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


@pytest.fixture
def runtime_env(tmp_path, monkeypatch):
    data = tmp_path / "lr-data"
    monkeypatch.setenv("AIHUB_LR_DATA_DIR", str(data))
    monkeypatch.setenv("AIHUB_LR_ADAPTER", "fixture")
    monkeypatch.setenv("AIHUB_LR_SECRET", "test-secret-value-32chars-min!!")
    port = _free_port()
    monkeypatch.setenv("AIHUB_LR_PORT", str(port))
    cfg = RuntimeConfig.from_env()
    cfg.port = port
    cfg.data_dir = data
    cfg.adapter = "fixture"
    cfg.secret = "test-secret-value-32chars-min!!"
    cfg.max_concurrent_inferences = 1
    cfg.max_queue_depth = 2
    cfg.inference_timeout_sec = 30.0
    cfg.ensure_dirs()
    cfg.validate_bind()
    reset_metrics_for_tests()
    return cfg


def _auth_headers(secret: str) -> dict[str, str]:
    tok = mint_token(secret=secret, origin="vscode-extension")
    return {
        "Authorization": f"Bearer {tok.token}",
        "x-aihub-client": "pytest-hardening",
        "Origin": "vscode-webview://test",
    }


def test_privilege_tools_forbidden():
    with pytest.raises(PrivilegeError, match="tools_forbidden"):
        assert_no_runtime_tool_execution(tools=[{"type": "function", "function": {"name": "shell"}}])
    assert_no_runtime_tool_execution(tools=None)
    assert_no_runtime_tool_execution(tools=[])


def test_safe_log_redacts_secrets_and_prompts():
    assert redact_value("api_key", "sk-live-secret") == "***"
    assert redact_value("authorization", "Bearer x") == "***"
    extra = safe_extra(password="hunter2", messages=[{"role": "user", "content": "secret prompt"}])
    assert extra["password"] == "***"
    assert "secret prompt" not in str(extra["messages"])


def test_validate_chat_input_bounds():
    limits = IsolationLimits(max_messages=2, max_message_chars=10, max_total_input_chars=15, max_context_tokens=100)
    validate_chat_input([{"role": "user", "content": "hi"}], context_tokens=1, limits=limits)
    with pytest.raises(IsolationError, match="too_many_messages"):
        validate_chat_input(
            [{"role": "user", "content": "a"}, {"role": "user", "content": "b"}, {"role": "user", "content": "c"}],
            context_tokens=1,
            limits=limits,
        )
    with pytest.raises(IsolationError, match="message_too_large"):
        validate_chat_input([{"role": "user", "content": "x" * 20}], context_tokens=1, limits=limits)
    with pytest.raises(IsolationError, match="context_too_large"):
        validate_chat_input([{"role": "user", "content": "ok"}], context_tokens=9999, limits=limits)


@pytest.mark.asyncio
async def test_request_gate_queue_full():
    gate = RequestGate(IsolationLimits(max_concurrent_inferences=1, max_queue_depth=1))
    entered = asyncio.Event()
    release = asyncio.Event()

    async def holder():
        async with gate.acquire():
            entered.set()
            await release.wait()

    t = asyncio.create_task(holder())
    await entered.wait()

    async def waiter():
        async with gate.acquire():
            pass

    # One waiter fills the queue
    w = asyncio.create_task(waiter())
    await asyncio.sleep(0.05)
    with pytest.raises(IsolationError, match="queue_full"):
        async with gate.acquire():
            pass
    release.set()
    await t
    await w


def test_process_manager_max_children(tmp_path):
    pm = ProcessManager(max_children=1)
    # Spawn fixture-like python -m is allowlisted; use a quick exiting process
    # First child: python -c is NOT allowlisted args — use fixture module would hang.
    # Instead verify the cap raises before spawn when a fake alive child exists.
    import time

    from ai_hub_local_runtime.process_manager import ManagedProcess

    fake = ManagedProcess(name="fake", argv=["python"], pid=1, started_at=time.time())

    class _Alive:
        def poll(self):
            return None

    fake.proc = _Alive()  # type: ignore[assignment]
    pm._children["fake"] = fake
    with pytest.raises(ProcessPolicyError, match="max_children"):
        pm.spawn("other", "python", ["-m", "ai_hub_local_runtime.fixture_engine", "--host", "127.0.0.1", "--port", "1"])


def test_diagnostics_excludes_secrets(runtime_env):
    from ai_hub_local_runtime.profiler import HardwareProfiler

    (runtime_env.data_dir / "secret.txt").write_text(runtime_env.secret, encoding="utf-8")
    hw = HardwareProfiler(data_dir=runtime_env.data_dir, min_free_disk_mb=1)
    report = build_diagnostics_report(cfg=runtime_env, profiler=hw, metrics=get_metrics())
    blob = str(report)
    assert runtime_env.secret not in blob
    assert report["redaction"]["secrets_excluded"] is True
    assert report["secret_present"] is True
    assert "password" not in blob.lower() or "secret_present" in blob


@pytest.mark.asyncio
async def test_api_rejects_tools_and_reports_metrics(runtime_env):
    from httpx import ASGITransport

    pm = ProcessManager(max_children=runtime_env.max_child_processes)
    adapter = FixtureAdapter(runtime_env, pm)
    residency = ResidencyManager(adapter, max_loaded=2)
    app = create_app(
        runtime_env, adapter=adapter, pm=pm, residency=residency, secret=runtime_env.secret
    )
    transport = ASGITransport(app=app)
    try:
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            async with app.router.lifespan_context(app):
                headers = _auth_headers(runtime_env.secret)
                denied = await client.post(
                    "/v1/chat/completions",
                    json={
                        "messages": [{"role": "user", "content": "hi"}],
                        "model": "fixture-tiny",
                        "tools": [{"type": "function", "function": {"name": "run"}}],
                    },
                    headers=headers,
                )
                assert denied.status_code == 403, denied.text
                assert denied.json()["detail"] == "tools_forbidden_on_local_runtime"

                ok = await client.post(
                    "/v1/chat/completions",
                    json={
                        "messages": [{"role": "user", "content": "hi"}],
                        "model": "fixture-tiny",
                    },
                    headers={**headers, "x-correlation-id": "corr-test-1", "x-aihub-task-id": "task-9"},
                )
                assert ok.status_code == 200, ok.text
                body = ok.json()
                assert body["correlation_id"] == "corr-test-1"
                assert body["choices"][0]["message"]["tool_calls"] is None
                assert "trace" in body

                too_big = await client.post(
                    "/v1/chat/completions",
                    json={
                        "messages": [{"role": "user", "content": "x" * (runtime_env.max_message_chars + 1)}],
                        "model": "fixture-tiny",
                    },
                    headers=headers,
                )
                assert too_big.status_code == 413

                metrics = await client.get("/v1/metrics", headers=headers)
                assert metrics.status_code == 200
                m = metrics.json()["metrics"]
                assert m["counters"].get("local_requests", 0) >= 1
                assert m["counters"].get("privilege_denied", 0) >= 1

                diag = await client.get(
                    "/v1/diagnostics",
                    headers={**headers, "x-aihub-ide-version": "1.2.3-test"},
                )
                assert diag.status_code == 200
                report = diag.json()
                assert report["versions"]["ide"] == "1.2.3-test"
                assert runtime_env.secret not in str(report)
                assert report["self_check"]["checks"]
                assert report["adapter"]["capabilities"].get("tools") is False
    finally:
        await adapter.stop()
        pm.terminate_all(reason="test_end")


@pytest.mark.asyncio
async def test_engine_crash_does_not_kill_runtime_api(runtime_env):
    """Kill fixture engine child; Runtime API stays up and reports not_ready/fault path."""
    from httpx import ASGITransport

    pm = ProcessManager(max_children=4)
    adapter = FixtureAdapter(runtime_env, pm)
    residency = ResidencyManager(adapter, max_loaded=2)
    app = create_app(
        runtime_env, adapter=adapter, pm=pm, residency=residency, secret=runtime_env.secret
    )
    transport = ASGITransport(app=app)
    try:
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            async with app.router.lifespan_context(app):
                headers = _auth_headers(runtime_env.secret)
                child = pm.get("fixture_engine")
                assert child and child.proc and child.is_alive()
                child.proc.kill()
                child.proc.wait(timeout=10)
                # Runtime process (this test) still serves health
                h = await client.get("/health")
                assert h.status_code == 200
                # Inference fails closed without crashing the app
                chat = await client.post(
                    "/v1/chat/completions",
                    json={"messages": [{"role": "user", "content": "hi"}], "model": "fixture-tiny"},
                    headers=headers,
                )
                assert chat.status_code in {400, 502, 503}
                # Recover residency bookkeeping
                await residency.recover_after_runtime_fault()
                assert residency.snapshot()["loaded"] == []
    finally:
        try:
            await adapter.stop()
        except Exception:  # noqa: BLE001
            pass
        pm.terminate_all(reason="test_end")


@pytest.mark.asyncio
async def test_memory_pressure_triggers_eviction(runtime_env):
    import time as _time

    from ai_hub_local_runtime.residency import ResidentModel

    pm = ProcessManager()
    adapter = FixtureAdapter(runtime_env, pm)
    residency = ResidencyManager(adapter, max_loaded=2, idle_timeout_sec=0.01)
    try:
        await adapter.start()
        now = _time.time()
        # Two idle residents (fixture adapter only exposes one real model id)
        for mid in ("resident-a", "resident-b"):
            residency._models[mid] = ResidentModel(
                model_id=mid, loaded_at=now, last_used=now - 60.0, ram_mb=512
            )
            residency._order.append(mid)
        residency.set_pressure("critical")
        evicted = await residency.tick()
        assert len(evicted) >= 1
        assert len(residency.snapshot()["loaded"]) < 2
    finally:
        await adapter.stop()
        pm.terminate_all(reason="test_end")


@pytest.mark.asyncio
async def test_soak_serial_inferences(runtime_env):
    """Bounded soak — many real fixture inferences; success rate tracked."""
    from httpx import ASGITransport

    pm = ProcessManager(max_children=2)
    adapter = FixtureAdapter(runtime_env, pm)
    residency = ResidencyManager(adapter, max_loaded=1)
    app = create_app(
        runtime_env, adapter=adapter, pm=pm, residency=residency, secret=runtime_env.secret
    )
    transport = ASGITransport(app=app)
    n = 12
    ok_n = 0
    try:
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            async with app.router.lifespan_context(app):
                headers = _auth_headers(runtime_env.secret)
                for i in range(n):
                    r = await client.post(
                        "/v1/chat/completions",
                        json={
                            "messages": [{"role": "user", "content": f"ping-{i}"}],
                            "model": "fixture-tiny",
                        },
                        headers=headers,
                    )
                    if r.status_code == 200:
                        ok_n += 1
                assert ok_n == n
                snap = get_metrics().snapshot()
                rate = snap["derived"]["local_success_rate"]
                assert rate is not None and rate >= 0.99
    finally:
        await adapter.stop()
        pm.terminate_all(reason="test_end")


def test_cli_diagnose_runs(runtime_env, monkeypatch):
    from ai_hub_local_runtime.cli import app
    from typer.testing import CliRunner

    monkeypatch.setenv("AIHUB_LR_DATA_DIR", str(runtime_env.data_dir))
    monkeypatch.setenv("AIHUB_LR_HOST", "127.0.0.1")
    monkeypatch.setenv("AIHUB_LR_PORT", str(runtime_env.port))
    runner = CliRunner()
    result = runner.invoke(app, ["diagnose", "--json", "--no-probe"])
    # --no-probe may not exist if Option is probe=True with --no-probe from typer
    if result.exit_code != 0 and "No such option" in (result.output or ""):
        result = runner.invoke(app, ["diagnose", "--json"])
    assert result.exit_code in {0, 1}, result.output
    assert "runtime" in result.output
    assert runtime_env.secret not in result.output
