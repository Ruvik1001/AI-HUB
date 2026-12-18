"""MCP HTTP network security — policy adapter, redirects, no global private bypass."""

from __future__ import annotations

import pytest
from ai_hub_mcp_manager.errors import McpRuntimeError
from ai_hub_mcp_manager.network_policy import validate_mcp_http_url
from ai_hub_mcp_manager.secure_http import authorize_mcp_url, safe_follow_redirects


def test_validate_blocks_localhost():
    with pytest.raises(McpRuntimeError) as ei:
        validate_mcp_http_url("http://127.0.0.1:9/mcp")
    assert ei.value.error.code == "ssrf_blocked"
    assert ei.value.error.retryable is False


def test_legacy_allow_private_kwarg_ignored():
    with pytest.raises(McpRuntimeError):
        validate_mcp_http_url("http://127.0.0.1/mcp", allow_private=True)


def test_env_allow_private_ignored(monkeypatch):
    monkeypatch.setenv("AIHUB_MCP_ALLOW_PRIVATE", "1")
    with pytest.raises(McpRuntimeError):
        validate_mcp_http_url("http://10.0.0.1/mcp")


def test_allowlist_enables_private_endpoint():
    cfg = {
        "egress_allowlist": {
            "owner": "ops@example",
            "note": "lab mcp",
            "rules": ["10.0.0.5:8443"],
        },
        "allow_insecure_http": False,
        "_resolve_fn": lambda h, p: ["10.0.0.5"],
    }
    dest = authorize_mcp_url("https://10.0.0.5:8443/mcp", config=cfg)
    assert dest.pinned_ip == "10.0.0.5"
    assert dest.allowlist_used


def test_allowlist_does_not_open_adjacent():
    cfg = {
        "egress_allowlist": ["10.0.0.5:8443"],
        "_resolve_fn": lambda h, p: ["10.0.0.6"],
    }
    with pytest.raises(McpRuntimeError):
        authorize_mcp_url("https://10.0.0.6:8443/mcp", config=cfg)


@pytest.mark.asyncio
async def test_redirect_to_private_blocked():
    import httpx2

    hops = {"n": 0}

    def handler(request: httpx2.Request) -> httpx2.Response:
        hops["n"] += 1
        if hops["n"] == 1:
            return httpx2.Response(302, headers={"location": "https://127.0.0.1/secret"}, request=request)
        return httpx2.Response(200, json={"ok": True}, request=request)

    # Use MockTransport for the "public" hop without pin; exercise safe_follow_redirects authorize
    transport = httpx2.MockTransport(handler)
    async with httpx2.AsyncClient(transport=transport, follow_redirects=False) as client:
        cfg = {"_resolve_fn": lambda h, p: ["93.184.216.34"]}
        with pytest.raises(McpRuntimeError) as ei:
            await safe_follow_redirects(
                client,
                "GET",
                "https://example.com/start",
                config=cfg,
                headers={"Authorization": "Bearer secret-token"},
            )
        assert ei.value.error.code == "ssrf_blocked"


@pytest.mark.asyncio
async def test_redirect_strips_auth_cross_origin():
    from ai_hub_core.outbound_policy import strip_auth_headers_for_cross_origin as strip

    stripped = strip({"Authorization": "Bearer x", "X-Id": "1"})
    assert "Authorization" not in stripped and stripped["X-Id"] == "1"


def test_query_token_rejected():
    with pytest.raises(McpRuntimeError):
        validate_mcp_http_url("https://example.com/mcp?access_token=abc")
