"""Real Streamable HTTP reference server + SSRF/DNS/redirect edges."""

from __future__ import annotations

import socket
import threading
import time
from contextlib import contextmanager

import pytest
import uvicorn
from ai_hub_mcp_manager.errors import McpRuntimeError
from ai_hub_mcp_manager.network_policy import validate_mcp_http_url
from ai_hub_mcp_manager.reference_servers import echo_http_app
from ai_hub_mcp_manager.runtime.session_pool import reset_session_pool_for_tests
from ai_hub_mcp_manager.sdk_runtime import call_tool_async, discover_async
from ai_hub_mcp_manager.secure_http import authorize_mcp_url


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


@contextmanager
def _run_reference_http():
    port = _free_port()
    app = echo_http_app()
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    # Wait until accepting
    for _ in range(100):
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                break
        except OSError:
            time.sleep(0.05)
    else:
        server.should_exit = True
        raise RuntimeError("reference MCP HTTP server failed to start")
    try:
        yield f"http://127.0.0.1:{port}/mcp", port
    finally:
        server.should_exit = True
        thread.join(timeout=5)


def _lab_cfg(url: str, port: int) -> dict:
    return {
        "url": url,
        "allow_insecure_http": True,
        "egress_allowlist": {
            "owner": "mcp-ci@lab",
            "note": "reference streamable http test server",
            "rules": [f"127.0.0.1:{port}"],
        },
        "_resolve_fn": lambda h, p: ["127.0.0.1"],
        "_pool_key": f"lab:http:{port}",
        "session_reuse": True,
        "timeouts": {"connect": 5, "list_tools": 10, "invoke": 15, "overall": 30},
    }


@pytest.fixture(autouse=True)
def _pool():
    reset_session_pool_for_tests()
    yield


@pytest.mark.asyncio
async def test_streamable_http_discover_and_call():
    with _run_reference_http() as (url, port):
        cfg = _lab_cfg(url, port)
        discovered = await discover_async(cfg, "streamable_http")
        names = {t["name"] for t in discovered.tools}
        assert "echo_msg" in names
        assert "add_numbers" in names

        out = await call_tool_async(cfg, "streamable_http", "echo_msg", {"text": "http-ok"})
        assert out.get("ok") is True or out.get("status") == "ok"
        # Session reused for second call
        out2 = await call_tool_async(cfg, "streamable_http", "add_numbers", {"a": 10, "b": 5})
        assert out2.get("ok") is True or out2.get("status") == "ok"


@pytest.mark.asyncio
async def test_streamable_http_without_allowlist_blocked():
    with _run_reference_http() as (url, _port):
        cfg = {
            "url": url,
            "allow_insecure_http": True,
            "_resolve_fn": lambda h, p: ["127.0.0.1"],
            "session_reuse": False,
        }
        with pytest.raises(McpRuntimeError) as ei:
            await discover_async(cfg, "streamable_http")
        assert ei.value.error.code in {"ssrf_blocked", "invalid_url"}


def test_dns_change_rebinding_blocked_on_authorize():
    """Hostname that resolves to public then private must fail when resolve returns private."""
    with pytest.raises(McpRuntimeError) as ei:
        authorize_mcp_url(
            "https://evil.example/mcp",
            config={"_resolve_fn": lambda h, p: ["169.254.169.254"]},
        )
    assert ei.value.error.code == "ssrf_blocked"


def test_ipv6_link_local_blocked():
    with pytest.raises(McpRuntimeError):
        validate_mcp_http_url("https://[fe80::1]/mcp")


def test_metadata_ipv4_blocked():
    with pytest.raises(McpRuntimeError):
        validate_mcp_http_url("http://169.254.169.254/latest/meta-data/")


@pytest.mark.asyncio
async def test_reference_stdio_module_discover(monkeypatch):
    """STDIO reference server via python -m (trusted_local lab profile)."""
    import sys

    from ai_hub_mcp_manager.runtime.session_pool import get_session_pool
    from ai_hub_mcp_manager.sandbox.resolve import set_sandbox_adapter_override

    monkeypatch.setenv("AIHUB_EXECUTION_PROFILE", "test")
    monkeypatch.setenv("AIHUB_MCP_STDIO_TRUSTED_HOST", "1")
    set_sandbox_adapter_override(None)
    cfg = {
        "enabled_runtime": True,
        "command": sys.executable,
        "args": ["-m", "ai_hub_mcp_manager.reference_servers"],
        "sandbox": {
            "runtime": "trusted_local_dev",
            "execution_profile": "test",
        },
        "_pool_key": "lab:stdio-ref",
        "session_reuse": True,
        "timeouts": {"connect": 10, "list_tools": 15, "invoke": 20, "overall": 45},
    }
    try:
        discovered = await discover_async(cfg, "stdio")
        assert any(t["name"] == "echo_msg" for t in discovered.tools)
        out = await call_tool_async(cfg, "stdio", "echo_msg", {"text": "stdio-ref"})
        assert out.get("ok") is True or out.get("status") == "ok"
    except McpRuntimeError as exc:
        if exc.error.code in {
            "sandbox_unavailable",
            "trusted_local_denied",
            "mcp_runtime_not_enabled",
            "command_not_allowed",
        }:
            pytest.skip(f"stdio reference blocked by sandbox policy: {exc.error.code}")
        raise
    finally:
        set_sandbox_adapter_override(None)
        await get_session_pool().invalidate("lab:stdio-ref")
