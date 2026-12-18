"""Allowlist for STDIO MCP executables (deny arbitrary user binaries)."""

from __future__ import annotations

import os
import shutil
from pathlib import Path

from ai_hub_mcp_manager.errors import McpRuntimeError

# Basenames only — resolved via PATH or absolute path last component.
_DEFAULT_ALLOW = frozenset(
    {
        "uv",
        "uvx",
        "npx",
        "npm",
        "node",
        "python",
        "python3",
        "py",
    }
)


def stdio_command_allowed(command: str) -> None:
    """Raise if command is not allowlisted."""
    cmd = (command or "").strip()
    if not cmd:
        raise McpRuntimeError("missing_stdio_command", "STDIO command required")
    extra = {
        x.strip().lower()
        for x in (os.getenv("AIHUB_MCP_STDIO_ALLOW") or "").split(",")
        if x.strip()
    }
    allow = _DEFAULT_ALLOW | extra
    name = Path(cmd).name.lower()
    # Windows: python.exe
    if name.endswith(".exe"):
        name = name[:-4]
    if name not in allow:
        raise McpRuntimeError(
            "stdio_command_denied",
            f"executable {name!r} not in MCP STDIO allowlist",
            details={"hint": "set AIHUB_MCP_STDIO_ALLOW or use uv/uvx/npx/python"},
        )
    # Reject shell metacharacters in command path
    if any(c in cmd for c in (";", "|", "&", "`", "$", "\n")):
        raise McpRuntimeError("stdio_command_denied", "shell metacharacters in command")


def resolve_command(command: str) -> str:
    """Prefer absolute path when available."""
    stdio_command_allowed(command)
    if Path(command).is_file():
        return command
    found = shutil.which(command)
    return found or command
