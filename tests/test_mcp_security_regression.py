"""MCP security regression gate — invariants that must not regress.

Covers SSRF fail-closed, grant revoke race (pre_side_effect), env scrub, and
spoof-key stripping in one focused suite so CI always exercises the hard edges.
"""

from __future__ import annotations

import uuid
from unittest.mock import AsyncMock

import pytest
from ai_hub_core.tool_registry import RiskClass
from ai_hub_mcp_manager.authz import (
    REASON_ALLOWED,
    REASON_GRANT_REVOKED,
    AuthzDecision,
    McpAuthzContext,
    strip_scope_spoof_keys,
)
from ai_hub_mcp_manager.errors import McpInvokeDenied, McpRuntimeError
from ai_hub_mcp_manager.manager import McpManager
from ai_hub_mcp_manager.network_policy import validate_mcp_http_url
from ai_hub_mcp_manager.sandbox.env_scrub import merge_sandbox_env, scrub_host_env


def test_ssrf_localhost_blocked():
    with pytest.raises(McpRuntimeError) as ei:
        validate_mcp_http_url("http://127.0.0.1:9/mcp")
    assert ei.value.error.code == "ssrf_blocked"


def test_ssrf_query_token_rejected():
    with pytest.raises(McpRuntimeError):
        validate_mcp_http_url("https://example.com/mcp?access_token=abc")


def test_spoof_keys_stripped():
    cleaned = strip_scope_spoof_keys(
        {"text": "hi", "project_id": str(uuid.uuid4()), "hub_id": "evil", "user_id": "x"}
    )
    assert cleaned == {"text": "hi"}


def test_env_scrub_drops_jwt(monkeypatch):
    monkeypatch.setenv("JWT_SECRET", "super-secret-value")
    monkeypatch.setenv("LANG", "C.UTF-8")
    host = scrub_host_env()
    assert "JWT_SECRET" not in host
    merged = merge_sandbox_env(
        config_env={"MODE": "x", "API_TOKEN": "leak"},
        inherit_host=False,
    )
    assert "API_TOKEN" not in merged
    assert merged.get("MODE") == "x"


@pytest.mark.asyncio
async def test_pre_side_effect_revoke_race_denied():
    """Grant allowed at entry, revoked before call_tool → deny (second authorize)."""
    mgr = McpManager(session=AsyncMock(), hub_id="hub-reg")
    server_id = uuid.uuid4()
    ctx = McpAuthzContext(hub_id="hub-reg", user_id=uuid.uuid4(), role="owner")

    allow = AuthzDecision(True, REASON_ALLOWED, decision_id="d1", matching_grant_ids=["g1"])
    deny = AuthzDecision(False, REASON_GRANT_REVOKED, decision_id="d2", matching_grant_ids=[])

    calls = {"n": 0}

    async def authorize(**_kwargs):
        calls["n"] += 1
        return allow if calls["n"] == 1 else deny

    mgr.authorize_tool = authorize  # type: ignore[method-assign]

    class _Server:
        id = server_id
        transport = "memory"
        config = {"fixture": "echo", "enabled_runtime": True}
        enabled = True
        name = "echo"

    mgr.get_server = AsyncMock(return_value=_Server())  # type: ignore[method-assign]
    mgr._risk_for_tool = lambda *_a, **_k: RiskClass.READ  # type: ignore[method-assign]
    mgr.session = AsyncMock()

    with pytest.raises(McpInvokeDenied) as ei:
        await mgr.invoke(
            server_id=server_id,
            tool="echo_msg",
            arguments={"text": "x"},
            ctx=ctx,
            approved=True,
        )
    assert ei.value.reason_code == REASON_GRANT_REVOKED
    assert calls["n"] == 2
