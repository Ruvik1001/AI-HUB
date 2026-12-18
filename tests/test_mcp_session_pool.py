"""MCP session pool — reuse, ping, invalidate, no process-per-call for memory."""

from __future__ import annotations

import pytest
from ai_hub_mcp_manager.runtime.session_pool import (
    get_session_pool,
    pool_key,
    reset_session_pool_for_tests,
    resolve_pool_key,
    session_reuse_enabled,
)
from ai_hub_mcp_manager.sdk_runtime import call_tool_async, discover_async


@pytest.fixture(autouse=True)
def _fresh_pool():
    pool = reset_session_pool_for_tests()
    yield pool


def test_session_reuse_flag_defaults():
    assert session_reuse_enabled({}) is True
    assert session_reuse_enabled({"session_reuse": False}) is False
    assert session_reuse_enabled({"_force_new_session": True}) is False


def test_pool_key_helpers():
    assert pool_key(hub_id="h1", server_id="s1") == "h1:s1"
    assert resolve_pool_key({"_pool_key": "custom"}, "memory") == "custom"
    assert resolve_pool_key(
        {"_sandbox_audit": {"hub_id": "h", "server_id": "s"}}, "stdio"
    ) == "h:s"


@pytest.mark.asyncio
async def test_memory_session_reused_across_calls():
    cfg = {
        "fixture": "echo",
        "enabled_runtime": True,
        "_pool_key": "test:echo-memory",
        "session_reuse": True,
    }
    r1 = await discover_async(cfg, "memory")
    assert r1.tools
    pool = get_session_pool()
    snap1 = pool.metrics_snapshot()
    assert snap1["opens"] == 1
    assert snap1["active"] == 1

    out = await call_tool_async(cfg, "memory", "echo_msg", {"text": "pooled"})
    assert out.get("ok") is True or out.get("status") == "ok"
    snap2 = pool.metrics_snapshot()
    assert snap2["opens"] == 1
    assert snap2["reuses"] >= 1
    assert snap2["active"] == 1

    out2 = await call_tool_async(cfg, "memory", "add_numbers", {"a": 2, "b": 3})
    assert out2.get("ok") is True or out2.get("status") == "ok"
    assert pool.metrics_snapshot()["opens"] == 1


@pytest.mark.asyncio
async def test_session_reuse_disabled_opens_each_time():
    cfg = {
        "fixture": "echo",
        "enabled_runtime": True,
        "_pool_key": "test:no-reuse",
        "session_reuse": False,
    }
    await discover_async(cfg, "memory")
    await call_tool_async(cfg, "memory", "echo_msg", {"text": "a"})
    # One-shot path never records pool opens
    assert get_session_pool().metrics_snapshot()["opens"] == 0


@pytest.mark.asyncio
async def test_invalidate_closes_session():
    cfg = {
        "fixture": "echo",
        "_pool_key": "test:invalidate",
    }
    await discover_async(cfg, "memory")
    pool = get_session_pool()
    assert pool.metrics_snapshot()["active"] == 1
    await pool.invalidate("test:invalidate")
    assert pool.metrics_snapshot()["active"] == 0
    assert pool.metrics_snapshot()["closes"] >= 1


@pytest.mark.asyncio
async def test_fingerprint_change_replaces_session():
    cfg = {
        "fixture": "echo",
        "_pool_key": "test:fp",
        "extra": "a",
    }
    await discover_async(cfg, "memory")
    pool = get_session_pool()
    opens_before = pool.metrics_snapshot()["opens"]
    cfg["extra"] = "b"  # changes fingerprint
    await discover_async(cfg, "memory")
    assert pool.metrics_snapshot()["opens"] > opens_before
