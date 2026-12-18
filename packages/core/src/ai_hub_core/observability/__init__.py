"""OpenTelemetry-compatible observability — safe by default, low cardinality."""

from ai_hub_core.observability.context import (
    TraceContext,
    attach_context,
    current_context,
    deployment_version,
    extract_from_headers,
    extract_from_mapping,
    inject_headers,
    inject_mapping,
    new_trace_id,
)
from ai_hub_core.observability.errors import OperatorDiagnostic, UserVisibleError, sanitize_error
from ai_hub_core.observability.metrics import METRICS, MetricsRegistry, record_http, record_job
from ai_hub_core.observability.sanitize import sanitize_attributes, scrub_text
from ai_hub_core.observability.tracing import end_span, start_span

__all__ = [
    "METRICS",
    "MetricsRegistry",
    "OperatorDiagnostic",
    "TraceContext",
    "UserVisibleError",
    "attach_context",
    "current_context",
    "deployment_version",
    "end_span",
    "extract_from_headers",
    "extract_from_mapping",
    "inject_headers",
    "inject_mapping",
    "new_trace_id",
    "record_http",
    "record_job",
    "sanitize_attributes",
    "sanitize_error",
    "scrub_text",
    "start_span",
]
