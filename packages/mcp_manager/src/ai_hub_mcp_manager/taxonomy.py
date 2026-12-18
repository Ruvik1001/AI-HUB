"""Typed MCP error taxonomy — configuration / auth / policy / network / protocol / server."""

from __future__ import annotations

import secrets
from enum import Enum
from typing import Any


class ErrorCategory(str, Enum):
    CONFIGURATION = "configuration"
    AUTHORIZATION = "authorization"
    POLICY = "policy"
    NETWORK = "network"
    PROTOCOL = "protocol"
    SERVER = "server"
    TIMEOUT = "timeout"
    CANCELLED = "cancelled"
    RESOURCE = "resource"  # size / schema / budget
    INTERNAL = "internal"


# Map stable error codes → category (extend as needed).
CODE_CATEGORY: dict[str, ErrorCategory] = {
    "mcp_runtime_not_enabled": ErrorCategory.CONFIGURATION,
    "unsupported_transport": ErrorCategory.CONFIGURATION,
    "missing_stdio_command": ErrorCategory.CONFIGURATION,
    "stdio_command_denied": ErrorCategory.CONFIGURATION,
    "sandbox_image_required": ErrorCategory.CONFIGURATION,
    "sandbox_image_unpinned": ErrorCategory.CONFIGURATION,
    "sandbox_image_digest_invalid": ErrorCategory.CONFIGURATION,
    "invalid_credentials_config": ErrorCategory.CONFIGURATION,
    "credential_ref_required": ErrorCategory.CONFIGURATION,
    "invalid_credential_ref": ErrorCategory.CONFIGURATION,
    "credential_unavailable": ErrorCategory.CONFIGURATION,
    "secret_ref_unsupported": ErrorCategory.CONFIGURATION,
    "sandbox_network_unjustified": ErrorCategory.CONFIGURATION,
    "sandbox_network_denied": ErrorCategory.CONFIGURATION,
    "invalid_url": ErrorCategory.CONFIGURATION,
    "ssrf_blocked": ErrorCategory.POLICY,
    "outbound_blocked": ErrorCategory.POLICY,
    "trusted_local_denied": ErrorCategory.POLICY,
    "not_authorized": ErrorCategory.AUTHORIZATION,
    "mcp_grant_missing": ErrorCategory.AUTHORIZATION,
    "mcp_grant_expired": ErrorCategory.AUTHORIZATION,
    "mcp_grant_revoked": ErrorCategory.AUTHORIZATION,
    "mcp_approval_required": ErrorCategory.POLICY,
    "mcp_tool_denied": ErrorCategory.POLICY,
    "mcp_viewer_denied": ErrorCategory.AUTHORIZATION,
    "mcp_project_mismatch": ErrorCategory.AUTHORIZATION,
    "mcp_hub_mismatch": ErrorCategory.AUTHORIZATION,
    "dns_failed": ErrorCategory.NETWORK,
    "connect_failed": ErrorCategory.NETWORK,
    "sandbox_unavailable": ErrorCategory.RESOURCE,
    "mcp_timeout": ErrorCategory.TIMEOUT,
    "mcp_connect_timeout": ErrorCategory.TIMEOUT,
    "mcp_initialize_timeout": ErrorCategory.TIMEOUT,
    "mcp_list_timeout": ErrorCategory.TIMEOUT,
    "mcp_invoke_timeout": ErrorCategory.TIMEOUT,
    "mcp_cancelled": ErrorCategory.CANCELLED,
    "mcp_protocol_error": ErrorCategory.PROTOCOL,
    "mcp_malformed_response": ErrorCategory.PROTOCOL,
    "mcp_schema_invalid": ErrorCategory.RESOURCE,
    "mcp_output_oversized": ErrorCategory.RESOURCE,
    "mcp_circuit_open": ErrorCategory.NETWORK,
    "mcp_server_error": ErrorCategory.SERVER,
    "mcp_call_failed": ErrorCategory.SERVER,
    "mcp_unhealthy": ErrorCategory.SERVER,
    "tool_name_collision": ErrorCategory.CONFIGURATION,
}


def new_correlation_id() -> str:
    return secrets.token_hex(8)


def categorize(code: str) -> ErrorCategory:
    return CODE_CATEGORY.get(code, ErrorCategory.INTERNAL)


def public_user_status(category: ErrorCategory) -> str:
    """Safe user-facing status label (no internals)."""
    return {
        ErrorCategory.CONFIGURATION: "configuration_error",
        ErrorCategory.AUTHORIZATION: "not_authorized",
        ErrorCategory.POLICY: "policy_denied",
        ErrorCategory.NETWORK: "unavailable",
        ErrorCategory.PROTOCOL: "protocol_error",
        ErrorCategory.SERVER: "server_error",
        ErrorCategory.TIMEOUT: "timeout",
        ErrorCategory.CANCELLED: "cancelled",
        ErrorCategory.RESOURCE: "resource_limit",
        ErrorCategory.INTERNAL: "error",
    }.get(category, "error")


def classify_exception(exc: BaseException) -> tuple[str, ErrorCategory, bool]:
    """Return (code, category, retryable) for unexpected exceptions."""
    name = type(exc).__name__
    msg = str(exc).lower()
    if isinstance(exc, TimeoutError) or "timeout" in name.lower() or "timed out" in msg:
        return "mcp_timeout", ErrorCategory.TIMEOUT, True
    if isinstance(exc, asyncio_CancelledError()) or "cancel" in name.lower():
        return "mcp_cancelled", ErrorCategory.CANCELLED, False
    if "connect" in msg or "connection" in msg or "name or service not known" in msg:
        return "connect_failed", ErrorCategory.NETWORK, True
    if "json" in msg or "parse" in msg or "validation" in msg:
        return "mcp_malformed_response", ErrorCategory.PROTOCOL, False
    return "mcp_call_failed", ErrorCategory.SERVER, True


def asyncio_CancelledError() -> type:
    import asyncio

    return asyncio.CancelledError


def operator_log_fields(
    *,
    correlation_id: str,
    code: str,
    category: ErrorCategory,
    server_id: str | None = None,
    tool: str | None = None,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    out: dict[str, Any] = {
        "correlation_id": correlation_id,
        "error_code": code,
        "error_category": category.value,
    }
    if server_id:
        out["server_id"] = server_id
    if tool:
        out["tool"] = tool
    if extra:
        out.update(extra)
    return out
