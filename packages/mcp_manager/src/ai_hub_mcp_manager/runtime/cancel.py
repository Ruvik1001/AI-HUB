"""End-to-end cancellation token for MCP connect / discover / invoke."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import Any

from ai_hub_mcp_manager.errors import McpRuntimeError


@dataclass
class CancelToken:
    """Cooperative cancel; set from API/worker abort paths."""

    event: asyncio.Event = field(default_factory=asyncio.Event)
    reason: str = "cancelled"

    def cancel(self, reason: str = "cancelled") -> None:
        self.reason = reason
        self.event.set()

    @property
    def cancelled(self) -> bool:
        return self.event.is_set()

    def raise_if_cancelled(self) -> None:
        if self.cancelled:
            raise McpRuntimeError(
                "mcp_cancelled",
                self.reason or "cancelled",
                retryable=False,
                details={"phase": "cancel_check"},
            )


def check_cancelled(config: dict[str, Any] | None) -> None:
    """Raise if config carries an active CancelToken or truthy `_cancel` flag."""
    cfg = config or {}
    token = cfg.get("_cancel_token")
    if isinstance(token, CancelToken):
        token.raise_if_cancelled()
    abort = cfg.get("_abort_check")
    if callable(abort) and abort():
        raise McpRuntimeError("mcp_cancelled", "aborted", retryable=False)
    if cfg.get("_cancel") is True:
        raise McpRuntimeError("mcp_cancelled", "cancelled", retryable=False)


def cancel_token_from_config(config: dict[str, Any] | None) -> CancelToken | None:
    token = (config or {}).get("_cancel_token")
    return token if isinstance(token, CancelToken) else None
