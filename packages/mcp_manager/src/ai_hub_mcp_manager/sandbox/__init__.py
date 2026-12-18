"""MCP STDIO sandbox — isolation boundary independent of McpManager authz.

Allowlisted executables (python/node/npx/…) are **not** a sandbox. Production
must launch untrusted STDIO servers only through a ``SandboxAdapter`` that
provides an OS/container/microVM boundary. Host execution is permitted only
via the explicitly marked ``trusted_local_dev`` profile.
"""

from __future__ import annotations

from ai_hub_mcp_manager.sandbox.contracts import (
    SandboxLaunchPlan,
    SandboxLimits,
    SandboxLaunchRequest,
)
from ai_hub_mcp_manager.sandbox.profiles import ExecutionProfile, resolve_execution_profile
from ai_hub_mcp_manager.sandbox.resolve import cleanup_stdio_launch, prepare_stdio_launch

__all__ = [
    "ExecutionProfile",
    "SandboxLaunchPlan",
    "SandboxLaunchRequest",
    "SandboxLimits",
    "cleanup_stdio_launch",
    "prepare_stdio_launch",
    "resolve_execution_profile",
]
