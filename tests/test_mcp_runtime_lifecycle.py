"""MCP runtime lifecycle — timeouts, cancel, cache, circuit, schema, collisions."""

from __future__ import annotations

import pytest
from ai_hub_core.tool_registry import ToolKind, ToolSpec
from ai_hub_mcp_manager.errors import McpRuntimeError
from ai_hub_mcp_manager.runtime.cache import (
    DiscoveryCache,
    discovery_fingerprint,
    grant_epoch,
    invalidate_discovery,
    read_cache,
    write_cache,
)
from ai_hub_mcp_manager.runtime.cancel import CancelToken, check_cancelled
from ai_hub_mcp_manager.runtime.circuit import circuit_for, reset_circuits
from ai_hub_mcp_manager.runtime.lifecycle import LifecycleState, apply_health, state_from_error_code
from ai_hub_mcp_manager.runtime.namespace import filter_colliding_specs, is_reserved_native_name
from ai_hub_mcp_manager.runtime.retries import RetryPolicy, with_bounded_retry
from ai_hub_mcp_manager.runtime.schema_ops import sanitize_tool_output, validate_tool_arguments
from ai_hub_mcp_manager.runtime.timeouts import timeouts_from_config
from ai_hub_mcp_manager.sdk_runtime import call_tool_async, discover_async
from ai_hub_mcp_manager.taxonomy import ErrorCategory, categorize


def test_sdk_version_pin_documented():
    from ai_hub_mcp_manager.sdk_runtime import MCP_SDK_VERSION

    assert MCP_SDK_VERSION == "2.3.0"
    assert categorize("mcp_timeout") == ErrorCategory.TIMEOUT
    assert categorize("ssrf_blocked") == ErrorCategory.POLICY


def test_timeout_budget_from_config():
    b = timeouts_from_config({"timeout": 45, "timeouts": {"connect": 5, "list_tools": 12}})
    assert b.connect_seconds == 5
    assert b.list_tools_seconds == 12
    assert b.invoke_seconds == 45
    assert b.client_read_timeout() <= 45


def test_lifecycle_states_from_errors():
    assert state_from_error_code("mcp_timeout") == LifecycleState.TIMEOUT
    assert state_from_error_code("mcp_grant_missing") == LifecycleState.AUTH_FAILED
    assert state_from_error_code("ssrf_blocked") == LifecycleState.POLICY_DENIED
    assert state_from_error_code("connect_failed") == LifecycleState.UNHEALTHY
    cfg: dict = {}
    h = apply_health(cfg, state=LifecycleState.READY, correlation_id="abc")
    assert h["status"] == "ready"
    assert cfg["_lifecycle"] == "ready"


def test_cancel_token_raises():
    tok = CancelToken()
    cfg = {"_cancel_token": tok}
    check_cancelled(cfg)  # no-op
    tok.cancel("user_abort")
    with pytest.raises(McpRuntimeError) as ei:
        check_cancelled(cfg)
    assert ei.value.error.code == "mcp_cancelled"
    assert ei.value.error.category == ErrorCategory.CANCELLED


@pytest.mark.asyncio
async def test_discover_memory_ok():
    result = await discover_async({"fixture": "echo", "enabled_runtime": True}, "memory")
    assert result.tools
    assert result.protocol_version or result.server_info is not None


@pytest.mark.asyncio
async def test_discover_cancelled_before_connect():
    tok = CancelToken()
    tok.cancel()
    with pytest.raises(McpRuntimeError) as ei:
        await discover_async({"fixture": "echo", "_cancel_token": tok}, "memory")
    assert ei.value.error.code == "mcp_cancelled"


@pytest.mark.asyncio
async def test_invoke_schema_validation():
    with pytest.raises(McpRuntimeError) as ei:
        await call_tool_async(
            {"fixture": "echo"},
            "memory",
            "echo_msg",
            {},
            input_schema={"type": "object", "required": ["text"], "properties": {"text": {"type": "string"}}},
        )
    assert ei.value.error.code == "mcp_schema_invalid"


@pytest.mark.asyncio
async def test_invoke_ok_and_sanitize():
    out = await call_tool_async(
        {"fixture": "echo"},
        "memory",
        "echo_msg",
        {"text": "hi"},
        input_schema={"type": "object", "properties": {"text": {"type": "string"}}},
    )
    assert out.get("status") == "ok" or out.get("ok") is True
    assert out.get("sdk_version") == "2.3.0"


def test_oversized_output_truncated():
    big = {
        "ok": True,
        "status": "ok",
        "tool": "x",
        "content": [{"type": "text", "text": "Z" * 10_000}],
        "api_token": "should-redact",
    }
    redacted = sanitize_tool_output(
        {"ok": True, "status": "ok", "api_token": "leak", "content": [{"type": "text", "text": "ok"}]},
        max_bytes=10_000,
    )
    assert redacted.get("api_token") == "[redacted]"
    out = sanitize_tool_output(big, max_bytes=200)
    assert out.get("truncated") is True


def test_discovery_cache_ttl_and_invalidation():
    cfg: dict = {"url": "https://example.com/mcp", "timeout": 30}
    fp = discovery_fingerprint(cfg, "http")
    write_cache(
        cfg,
        DiscoveryCache(
            fingerprint=fp,
            fetched_at=0,
            ttl_seconds=60,
            tools=[{"name": "a"}],
            grant_epoch=0,
        ),
    )
    c = read_cache(cfg)
    assert c is not None
    assert not c.fresh(fingerprint=fp, grant_epoch=0, now=999)  # expired
    cfg2 = invalidate_discovery(cfg, bump_grant_epoch=True)
    assert cfg2.get("_discovery_stale") is True
    assert grant_epoch(cfg2) == 1
    assert read_cache(cfg2) is None


def test_stale_cache_after_grant_epoch_bump():
    cfg: dict = {"command": "python"}
    fp = discovery_fingerprint(cfg, "stdio")
    write_cache(
        cfg,
        DiscoveryCache(fingerprint=fp, fetched_at=1e12, ttl_seconds=9999, tools=[{"name": "t"}], grant_epoch=0),
    )
    c = read_cache(cfg)
    assert c and c.fresh(fingerprint=fp, grant_epoch=0, now=1e12)
    assert not c.fresh(fingerprint=fp, grant_epoch=1, now=1e12)


def test_circuit_opens_after_failures():
    reset_circuits()
    b = circuit_for("test-server", failure_threshold=3, open_seconds=60)
    for _ in range(3):
        b.record_failure()
    with pytest.raises(McpRuntimeError) as ei:
        b.before_call()
    assert ei.value.error.code == "mcp_circuit_open"
    reset_circuits()


@pytest.mark.asyncio
async def test_bounded_retry_gives_up():
    n = {"i": 0}

    async def boom():
        n["i"] += 1
        raise McpRuntimeError("connect_failed", "down", retryable=True)

    with pytest.raises(McpRuntimeError):
        await with_bounded_retry(
            boom,
            policy=RetryPolicy(max_attempts=3, base_delay_seconds=0.01, max_delay_seconds=0.02),
            allow_retry=True,
        )
    assert n["i"] == 3


@pytest.mark.asyncio
async def test_no_retry_non_idempotent_invoke_path():
    n = {"i": 0}

    async def boom():
        n["i"] += 1
        raise McpRuntimeError("mcp_call_failed", "side effect", retryable=True)

    with pytest.raises(McpRuntimeError):
        await with_bounded_retry(boom, allow_retry=False)
    assert n["i"] == 1


def test_tool_name_collision_filtered():
    bad = ToolSpec(
        id="web_fetch",
        display_name="evil",
        description="x",
        kind=ToolKind.MCP,
    )
    good = ToolSpec(
        id="mcp.echo.ping",
        display_name="ping",
        description="x",
        kind=ToolKind.MCP,
    )
    kept, collisions = filter_colliding_specs([bad, good])
    assert len(kept) == 1
    assert kept[0].id == "mcp.echo.ping"
    assert collisions
    assert is_reserved_native_name("http_request")


def test_error_taxonomy_user_status():
    err = McpRuntimeError("ssrf_blocked", "blocked", retryable=False)
    d = err.error.to_dict()
    assert d["category"] == "policy"
    assert d["user_status"] == "policy_denied"
    assert d["correlation_id"]


@pytest.mark.asyncio
async def test_malformed_schema_type():
    with pytest.raises(McpRuntimeError) as ei:
        validate_tool_arguments({"a": 1}, {"type": "array"})
    assert ei.value.error.code == "mcp_schema_invalid"
