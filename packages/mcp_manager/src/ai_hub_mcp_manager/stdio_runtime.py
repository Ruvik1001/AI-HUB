"""Deprecated hand-rolled STDIO client.

Prefer ``ai_hub_mcp_manager.sdk_runtime`` (official MCP Python SDK v2).
Kept only for emergency fallback references; new code must not call this.
"""

from __future__ import annotations

import warnings
from typing import Any


def run_stdio_tool(**kwargs: Any) -> dict[str, Any]:
    warnings.warn(
        "stdio_runtime.run_stdio_tool is deprecated; use sdk_runtime.call_tool_async",
        DeprecationWarning,
        stacklevel=2,
    )
    from ai_hub_mcp_manager.sdk_runtime import call_tool_sync

    command = str(kwargs.get("command") or "")
    args = kwargs.get("args") if isinstance(kwargs.get("args"), list) else []
    tool = str(kwargs.get("tool") or "")
    arguments = kwargs.get("arguments") if isinstance(kwargs.get("arguments"), dict) else {}
    timeout = float(kwargs.get("timeout") or 60)
    return call_tool_sync(
        {
            "enabled_runtime": True,
            "command": command,
            "args": args,
            "timeout": timeout,
        },
        "stdio",
        tool,
        arguments,
    )
