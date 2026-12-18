"""Stable internal MCP error contract."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class McpError:
    code: str
    message: str
    retryable: bool = False
    details: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": False,
            "status": "error",
            "error": self.code,
            "message": self.message,
            "retryable": self.retryable,
            "details": {k: v for k, v in self.details.items() if k not in _SECRET_KEYS},
        }


_SECRET_KEYS = frozenset(
    {"token", "access_token", "refresh_token", "password", "secret", "authorization", "api_key"}
)


class McpInvokeDenied(PermissionError):
    """Grant / policy denial."""


class McpRuntimeError(RuntimeError):
    def __init__(self, code: str, message: str, *, retryable: bool = False, details: dict | None = None):
        super().__init__(message)
        self.error = McpError(code, message, retryable=retryable, details=details or {})
