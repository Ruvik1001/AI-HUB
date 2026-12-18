"""Integration + process-level tests for Local Inference Runtime.

Uses the official fixture_engine subprocess (real HTTP server), not a mock of
adapter methods. Live Ollama/llama.cpp tests are opt-in markers.
"""

from __future__ import annotations

import os
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest
from ai_hub_llm.inference.provider import ChatMessage, GenerateRequest
from ai_hub_local_runtime.adapters.fixture import FixtureAdapter
from ai_hub_local_runtime.adapters.ollama import OllamaAdapter
from ai_hub_local_runtime.api.app import create_app
from ai_hub_local_runtime.auth import ensure_secret, mint_token
from ai_hub_local_runtime.config import RuntimeConfig
from ai_hub_local_runtime.process_manager import ProcessManager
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
    cfg.ensure_dirs()
    cfg.validate_bind()
    return cfg


@pytest.mark.asyncio
async def test_fixture_adapter_real_subprocess_generate(runtime_env):
    pm = ProcessManager()
    adapter = FixtureAdapter(runtime_env, pm)
    try:
        await adapter.start()
        health = await adapter.health()
        assert health.ok, health.detail
        # Prove a real child process exists
        child = pm.get("fixture_engine")
        assert child is not None and child.is_alive()
        assert child.pid and child.pid != os.getpid()
        result = await adapter.generate(
            GenerateRequest(
                messages=[ChatMessage(role="user", content="ping")],
                model_ref="fixture-tiny",
            )
        )
        assert result.content == "fixture-engine-ok"
        assert result.mocked is False
        assert adapter.capabilities().streaming is True
        assert adapter.capabilities().tools is False
        with pytest.raises(RuntimeError, match="tools_not_supported"):
            await adapter.generate(
                GenerateRequest(
                    messages=[ChatMessage(role="user", content="x")],
                    tools=[{"type": "function"}],
                )
            )
        chunks = []
        async for c in adapter.stream(
            GenerateRequest(messages=[ChatMessage(role="user", content="s")], stream=True)
        ):
            chunks.append(c)
        assert "".join(chunks) == "fixture-engine-ok"
    finally:
        await adapter.stop()
        pm.terminate_all(reason="test_end")


@pytest.mark.asyncio
async def test_runtime_api_asgi_chat_and_auth(runtime_env):
    from httpx import ASGITransport

    pm = ProcessManager()
    adapter = FixtureAdapter(runtime_env, pm)
    residency = ResidencyManager(adapter, max_loaded=2)
    secret = runtime_env.secret
    app = create_app(runtime_env, adapter=adapter, pm=pm, residency=residency, secret=secret)
    transport = ASGITransport(app=app)
    try:
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            # Lifespan: start adapter
            async with app.router.lifespan_context(app):
                h = await client.get("/health")
                assert h.status_code == 200
                assert h.json()["adapter"] == "fixture"
                # Auth required
                denied = await client.post(
                    "/v1/chat/completions",
                    json={"messages": [{"role": "user", "content": "hi"}], "model": "fixture-tiny"},
                    headers={"x-aihub-client": "test"},
                )
                assert denied.status_code == 401
                # Bootstrap token
                tok_resp = await client.post(
                    "/v1/auth/token",
                    json={"origin": "vscode-extension"},
                    headers={"x-aihub-bootstrap": secret},
                )
                assert tok_resp.status_code == 200, tok_resp.text
                token = tok_resp.json()["access_token"]
                # Origin forbidden
                bad_origin = await client.get(
                    "/v1/models",
                    headers={
                        "Authorization": f"Bearer {token}",
                        "Origin": "https://evil.example",
                    },
                )
                assert bad_origin.status_code == 403
                ok = await client.post(
                    "/v1/chat/completions",
                    json={
                        "messages": [{"role": "user", "content": "hi"}],
                        "model": "fixture-tiny",
                    },
                    headers={
                        "Authorization": f"Bearer {token}",
                        "x-aihub-client": "pytest",
                        "Origin": "vscode-webview://test",
                    },
                )
                assert ok.status_code == 200, ok.text
                body = ok.json()
                assert body["choices"][0]["message"]["content"] == "fixture-engine-ok"
                caps = await client.get(
                    "/v1/capabilities",
                    headers={"Authorization": f"Bearer {token}", "x-aihub-client": "pytest"},
                )
                assert caps.status_code == 200
                assert caps.json()["capabilities"]["privacy_local"] is True
                assert caps.json()["capabilities"]["tools"] is False
                nego = await client.post(
                    "/v1/capabilities/negotiate",
                    json={"required": ["tools"], "client_api_version": "1.0.0"},
                    headers={
                        "Authorization": f"Bearer {token}",
                        "x-aihub-client": "pytest",
                    },
                )
                assert nego.status_code == 200
                assert nego.json()["ok"] is False
    finally:
        await adapter.stop()
        pm.terminate_all(reason="test_end")


def test_runtime_process_level_serve(runtime_env, tmp_path):
    """Spawn Runtime as a separate OS process; hit loopback HTTP."""
    port = runtime_env.port
    data = runtime_env.data_dir
    secret = runtime_env.secret
    env = os.environ.copy()
    env.update(
        {
            "AIHUB_LR_DATA_DIR": str(data),
            "AIHUB_LR_PORT": str(port),
            "AIHUB_LR_HOST": "127.0.0.1",
            "AIHUB_LR_ADAPTER": "fixture",
            "AIHUB_LR_SECRET": secret,
            "PYTHONPATH": str(
                Path(__file__).resolve().parents[1]
                / "apps"
                / "local-runtime"
                / "src"
            )
            + os.pathsep
            + env.get("PYTHONPATH", ""),
        }
    )
    # Ensure ai_hub_llm importable from workspace
    root = Path(__file__).resolve().parents[1]
    for extra in (
        root / "packages" / "llm" / "src",
        root / "packages" / "core" / "src",
        root / "apps" / "local-runtime" / "src",
    ):
        env["PYTHONPATH"] = str(extra) + os.pathsep + env.get("PYTHONPATH", "")

    proc = subprocess.Popen(
        [sys.executable, "-m", "ai_hub_local_runtime", "serve"],
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        deadline = time.time() + 45
        ready = False
        while time.time() < deadline:
            if proc.poll() is not None:
                err = proc.stderr.read() if proc.stderr else ""
                pytest.fail(f"runtime exited early rc={proc.returncode} stderr={err[:800]}")
            try:
                r = httpx.get(f"http://127.0.0.1:{port}/ready", timeout=1.0, trust_env=False)
                if r.status_code == 200 and r.json().get("ready"):
                    ready = True
                    break
            except httpx.HTTPError:
                time.sleep(0.3)
        assert ready, "runtime not ready in time"
        tok = mint_token(secret=secret, origin="vscode-extension")
        chat = httpx.post(
            f"http://127.0.0.1:{port}/v1/chat/completions",
            json={"messages": [{"role": "user", "content": "hi"}], "model": "fixture-tiny"},
            headers={
                "Authorization": f"Bearer {tok.token}",
                "x-aihub-client": "pytest-process",
                "Origin": "vscode-webview://test",
            },
            timeout=30.0,
            trust_env=False,
        )
        assert chat.status_code == 200, chat.text
        assert chat.json()["choices"][0]["message"]["content"] == "fixture-engine-ok"
        # Runtime PID != fixture engine (isolation)
        diag = httpx.get(
            f"http://127.0.0.1:{port}/v1/diagnostics",
            headers={"Authorization": f"Bearer {tok.token}", "x-aihub-client": "pytest"},
            timeout=10.0,
            trust_env=False,
        )
        assert diag.status_code == 200
        procs = diag.json().get("processes") or []
        assert any(p.get("name") == "fixture_engine" and p.get("alive") for p in procs)
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=15)
        except subprocess.TimeoutExpired:
            proc.kill()


@pytest.mark.live_ollama
@pytest.mark.asyncio
async def test_live_ollama_if_available(tmp_path, monkeypatch):
    if not shutil.which("ollama"):
        pytest.skip("ollama binary not on PATH")
    monkeypatch.setenv("AIHUB_LR_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("AIHUB_LR_OLLAMA_MANAGE", "0")
    cfg = RuntimeConfig.from_env()
    cfg.adapter = "ollama"
    cfg.ollama_manage_process = False
    cfg.ensure_dirs()
    pm = ProcessManager()
    adapter = OllamaAdapter(cfg, pm)
    try:
        await adapter.start()
    except Exception as exc:
        pytest.skip(f"ollama not reachable: {exc}")
    health = await adapter.health()
    if not health.ok:
        pytest.skip(f"ollama unhealthy: {health.detail}")
    models = await adapter.list_models()
    if not models:
        pytest.skip("no ollama models pulled")
    model = models[0]["id"]
    result = await adapter.generate(
        GenerateRequest(
            messages=[ChatMessage(role="user", content="Reply with exactly: pong")],
            model_ref=model,
            max_tokens=8,
        )
    )
    assert isinstance(result.content, str) and len(result.content) > 0
    assert result.mocked is False
    await adapter.stop()
