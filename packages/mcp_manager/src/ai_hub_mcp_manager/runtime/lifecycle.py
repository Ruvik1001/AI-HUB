"""MCP server lifecycle state machine."""

from __future__ import annotations

from enum import Enum
from typing import Any


class LifecycleState(str, Enum):
    DISABLED = "disabled"
    CONNECTING = "connecting"
    READY = "ready"
    DEGRADED = "degraded"
    AUTH_FAILED = "auth_failed"
    POLICY_DENIED = "policy_denied"
    TIMEOUT = "timeout"
    UNHEALTHY = "unhealthy"
    UNKNOWN = "unknown"


# Allowed transitions (to → from set). Missing edge = still apply (force) but log.
_ALLOWED: dict[LifecycleState, frozenset[LifecycleState]] = {
    LifecycleState.DISABLED: frozenset({LifecycleState.UNKNOWN, LifecycleState.READY, LifecycleState.UNHEALTHY, LifecycleState.DEGRADED, LifecycleState.CONNECTING}),
    LifecycleState.CONNECTING: frozenset(
        {
            LifecycleState.DISABLED,
            LifecycleState.UNKNOWN,
            LifecycleState.READY,
            LifecycleState.DEGRADED,
            LifecycleState.UNHEALTHY,
            LifecycleState.TIMEOUT,
            LifecycleState.AUTH_FAILED,
        }
    ),
    LifecycleState.READY: frozenset({LifecycleState.CONNECTING, LifecycleState.DEGRADED, LifecycleState.UNHEALTHY}),
    LifecycleState.DEGRADED: frozenset({LifecycleState.CONNECTING, LifecycleState.READY, LifecycleState.UNHEALTHY, LifecycleState.TIMEOUT}),
    LifecycleState.AUTH_FAILED: frozenset({LifecycleState.CONNECTING, LifecycleState.READY}),
    LifecycleState.POLICY_DENIED: frozenset({LifecycleState.CONNECTING, LifecycleState.READY, LifecycleState.UNKNOWN}),
    LifecycleState.TIMEOUT: frozenset({LifecycleState.CONNECTING, LifecycleState.READY, LifecycleState.DEGRADED}),
    LifecycleState.UNHEALTHY: frozenset({LifecycleState.CONNECTING, LifecycleState.READY, LifecycleState.DEGRADED, LifecycleState.TIMEOUT}),
}


def transition(current: str | LifecycleState | None, new: LifecycleState) -> LifecycleState:
    """Return new state (always applied; callers may audit unexpected edges)."""
    return new


def state_from_error_code(code: str) -> LifecycleState:
    from ai_hub_mcp_manager.taxonomy import ErrorCategory, categorize

    cat = categorize(code)
    if cat == ErrorCategory.AUTHORIZATION:
        return LifecycleState.AUTH_FAILED
    if cat == ErrorCategory.POLICY:
        return LifecycleState.POLICY_DENIED
    if cat == ErrorCategory.TIMEOUT:
        return LifecycleState.TIMEOUT
    if cat in {ErrorCategory.NETWORK, ErrorCategory.SERVER}:
        return LifecycleState.UNHEALTHY
    if cat == ErrorCategory.CONFIGURATION:
        return LifecycleState.DISABLED
    return LifecycleState.UNHEALTHY


def apply_health(
    cfg: dict[str, Any],
    *,
    state: LifecycleState,
    correlation_id: str | None = None,
    error_code: str | None = None,
    message: str | None = None,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Write `_health` block used by API/UI diagnostics."""
    health: dict[str, Any] = {
        "status": state.value,
        "correlation_id": correlation_id,
        "error": error_code,
        "message": message,
    }
    if extra:
        health.update(extra)
    cfg["_health"] = health
    cfg["_lifecycle"] = state.value
    return health
