"""Stable internal MCP error contract with typed taxonomy."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from ai_hub_mcp_manager.taxonomy import (
    ErrorCategory,
    categorize,
    new_correlation_id,
    public_user_status,
)


@dataclass
class McpError:
    code: str
    message: str
    retryable: bool = False
    details: dict[str, Any] = field(default_factory=dict)
    category: ErrorCategory = ErrorCategory.INTERNAL
    correlation_id: str = field(default_factory=new_correlation_id)

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": False,
            "status": "error",
            "error": self.code,
            "message": self.message,
            "retryable": self.retryable,
            "category": self.category.value,
            "user_status": public_user_status(self.category),
            "correlation_id": self.correlation_id,
            "details": {k: v for k, v in self.details.items() if k not in _SECRET_KEYS},
        }


_SECRET_KEYS = frozenset(
    {"token", "access_token", "refresh_token", "password", "secret", "authorization", "api_key"}
)


class McpInvokeDenied(PermissionError):
    """Grant / policy denial. Public message is sanitized; reason_code for audit."""

    def __init__(
        self,
        message: str = "not_authorized",
        *,
        reason_code: str = "not_authorized",
        decision_id: str | None = None,
        correlation_id: str | None = None,
    ):
        super().__init__(message)
        self.reason_code = reason_code
        self.decision_id = decision_id
        self.correlation_id = correlation_id or new_correlation_id()
        self.category = categorize(reason_code)


class McpRuntimeError(RuntimeError):
    def __init__(
        self,
        code: str,
        message: str,
        *,
        retryable: bool = False,
        details: dict | None = None,
        category: ErrorCategory | None = None,
        correlation_id: str | None = None,
    ):
        super().__init__(message)
        self.error = McpError(
            code,
            message,
            retryable=retryable,
            details=details or {},
            category=category or categorize(code),
            correlation_id=correlation_id or new_correlation_id(),
        )
