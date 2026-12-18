"""MCP runtime lifecycle — timeouts, circuit breaker, cache, cancellation."""

from __future__ import annotations

from ai_hub_mcp_manager.runtime.cache import (
    DiscoveryCache,
    discovery_fingerprint,
    invalidate_discovery,
)
from ai_hub_mcp_manager.runtime.cancel import CancelToken, check_cancelled
from ai_hub_mcp_manager.runtime.circuit import CircuitBreaker, circuit_for
from ai_hub_mcp_manager.runtime.lifecycle import LifecycleState, apply_health, transition
from ai_hub_mcp_manager.runtime.retries import RetryPolicy, with_bounded_retry
from ai_hub_mcp_manager.runtime.schema_ops import sanitize_tool_output, validate_tool_arguments
from ai_hub_mcp_manager.runtime.session_pool import (
    SessionPool,
    get_session_pool,
    reset_session_pool_for_tests,
    shutdown_session_pool,
)
from ai_hub_mcp_manager.runtime.timeouts import TimeoutBudget, timeouts_from_config

__all__ = [
    "CancelToken",
    "CircuitBreaker",
    "DiscoveryCache",
    "LifecycleState",
    "RetryPolicy",
    "SessionPool",
    "TimeoutBudget",
    "apply_health",
    "check_cancelled",
    "circuit_for",
    "discovery_fingerprint",
    "get_session_pool",
    "invalidate_discovery",
    "reset_session_pool_for_tests",
    "sanitize_tool_output",
    "shutdown_session_pool",
    "timeouts_from_config",
    "transition",
    "validate_tool_arguments",
    "with_bounded_retry",
]
