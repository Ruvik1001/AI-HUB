"""Public facade — MCP Manager.

Callers use McpManager + authz types; do not import transport/sandbox internals.
"""

from __future__ import annotations

from ai_hub_mcp_manager.authz import AuthzDecision, McpAuthzContext
from ai_hub_mcp_manager.errors import McpError, McpInvokeDenied, McpRuntimeError
from ai_hub_mcp_manager.manager import McpManager
from ai_hub_mcp_manager.runtime.lifecycle import LifecycleState
from ai_hub_mcp_manager.taxonomy import ErrorCategory

__all__ = [
    "McpManager",
    "McpInvokeDenied",
    "McpRuntimeError",
    "McpError",
    "McpAuthzContext",
    "AuthzDecision",
    "LifecycleState",
    "ErrorCategory",
]
