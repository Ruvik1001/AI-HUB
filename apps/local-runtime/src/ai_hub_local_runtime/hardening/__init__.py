"""Production hardening — isolation, metrics, tracing, privilege, diagnostics."""

from ai_hub_local_runtime.hardening.diagnostics import build_diagnostics_report
from ai_hub_local_runtime.hardening.isolation import (
    IsolationError,
    IsolationLimits,
    PressureController,
    RequestGate,
    run_with_timeout,
    validate_chat_input,
)
from ai_hub_local_runtime.hardening.metrics import (
    MetricsRegistry,
    get_metrics,
    reset_metrics_for_tests,
)
from ai_hub_local_runtime.hardening.privilege import (
    PrivilegeError,
    assert_no_runtime_tool_execution,
)
from ai_hub_local_runtime.hardening.safe_log import log_event, redact_value, safe_extra
from ai_hub_local_runtime.hardening.trace import (
    Trace,
    get_correlation_id,
    new_correlation_id,
    set_request_ids,
)

__all__ = [
    "IsolationError",
    "IsolationLimits",
    "MetricsRegistry",
    "PressureController",
    "PrivilegeError",
    "RequestGate",
    "Trace",
    "assert_no_runtime_tool_execution",
    "build_diagnostics_report",
    "get_correlation_id",
    "get_metrics",
    "log_event",
    "new_correlation_id",
    "redact_value",
    "reset_metrics_for_tests",
    "run_with_timeout",
    "safe_extra",
    "set_request_ids",
    "validate_chat_input",
]
