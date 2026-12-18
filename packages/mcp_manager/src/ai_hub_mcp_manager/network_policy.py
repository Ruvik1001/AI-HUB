"""MCP HTTP URL gate — thin adapter over shared ``ai_hub_core.outbound_policy``.

Global ``AIHUB_MCP_ALLOW_PRIVATE`` and ``allow_private=`` request params are **removed**.
Private/LAN access requires per-server ``egress_allowlist`` (+ optional ``allow_insecure_http``).
"""

from __future__ import annotations

from typing import Any

from ai_hub_core.outbound_policy import AuthorizedDestination, OutboundPolicyError

from ai_hub_mcp_manager.errors import McpRuntimeError
from ai_hub_mcp_manager.secure_http import authorize_mcp_url


def validate_mcp_http_url(
    url: str,
    *,
    config: dict[str, Any] | None = None,
    **_ignored: Any,
) -> str:
    """Return normalized URL or raise McpRuntimeError.

    ``allow_private`` kwargs / env are ignored (no silent bypass). Pass
    ``config={'egress_allowlist': [...]}`` for explicit LAN allow.
    """
    _ = _ignored  # reject legacy allow_private without honoring it
    try:
        dest: AuthorizedDestination = authorize_mcp_url(url, config=config or {})
    except McpRuntimeError:
        raise
    except OutboundPolicyError as exc:
        raise McpRuntimeError(exc.code, exc.public_message, retryable=False) from exc
    return dest.url
