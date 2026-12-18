"""Privilege boundaries — models must not gain shell/FS via Runtime chat API."""

from __future__ import annotations

from typing import Any


class PrivilegeError(PermissionError):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def assert_no_runtime_tool_execution(
    *,
    tools: list[dict[str, Any]] | None,
    allow_tools: bool = False,
) -> None:
    """
    Local Runtime chat/completions must not execute tools or shell because a
    model requested them. Tool authz lives on Hub / IDE bridge — not here.
    """
    if allow_tools:
        return
    if tools:
        raise PrivilegeError("tools_forbidden_on_local_runtime")


def strip_tools_from_request(body_tools: list[dict[str, Any]] | None) -> None:
    """Return value unused — raise if present (fail closed)."""
    assert_no_runtime_tool_execution(tools=body_tools, allow_tools=False)


def assert_result_has_no_device_side_effects(result: dict[str, Any]) -> None:
    if result.get("shell_executed") or result.get("tools_executed"):
        raise PrivilegeError("result_claimed_side_effects")
