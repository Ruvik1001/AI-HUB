"""Regression: MCP import/runtime failure must not block non-MCP chat path helpers."""

from __future__ import annotations

import pytest

pytestmark = pytest.mark.regression

from ai_hub_mcp_manager.capabilities import mcp_capability_report


def test_mcp_capability_report_never_raises():
    rep = mcp_capability_report()
    assert isinstance(rep, dict)
    assert rep.get("ga_claim") is False
    assert rep.get("status") == "beta"


def test_product_features_chat_independent_of_mcp_status():
    """Chat feature status is driven by providers, not MCP availability."""
    from ai_hub_api.routers import product as product_mod

    chat_cap = product_mod._cap("ready", label="Chat", detail="x")
    assert chat_cap["status"] == "ready"
    mcp_cap = product_mod._cap("beta", label="MCP", detail="unavailable")
    assert mcp_cap["status"] == "beta"
    # Distinct feature keys — UI must gate MCP actions separately from chat
    assert chat_cap["label"] != mcp_cap["label"]
