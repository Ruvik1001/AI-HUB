"""Public facade — Agent Runtime + native Tool Policy helpers.

Does not export internal SSH/session plumbing or approval DB rows.
"""

from __future__ import annotations

from ai_hub_agents.approvals import is_dangerous_command, is_hard_banned
from ai_hub_agents.catalog import AgentCatalog, AgentSpec, route_agent
from ai_hub_agents.tool_parse import (
    extract_tool_calls_from_content,
    looks_like_tool_markup,
    strip_tool_markup,
)

__all__ = [
    "AgentCatalog",
    "AgentSpec",
    "route_agent",
    "is_dangerous_command",
    "is_hard_banned",
    "extract_tool_calls_from_content",
    "looks_like_tool_markup",
    "strip_tool_markup",
]
