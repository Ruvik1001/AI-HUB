"""Structured JSON logs with correlation IDs and redaction.

Never emit prompt bodies, credentials, or raw tool output.
"""

from __future__ import annotations

import json
import logging
import sys
import time
from typing import Any

from ai_hub_core.observability.context import current_context, deployment_version
from ai_hub_core.observability.sanitize import sanitize_attributes, scrub_text

_LOGGER = logging.getLogger("aihub")


def _base_fields() -> dict[str, Any]:
    ctx = current_context()
    fields: dict[str, Any] = {
        "ts": time.time(),
        "deployment_version": deployment_version(),
    }
    if ctx:
        fields["trace_id"] = ctx.trace_id
        fields["correlation_id"] = ctx.correlation_id or (ctx.trace_id[:16] if ctx.trace_id else None)
        fields["request_id"] = ctx.correlation_id or ctx.trace_id
        if ctx.job_id:
            fields["job_id"] = ctx.job_id
        if ctx.tenant_id:
            fields["tenant_id"] = ctx.tenant_id
        if ctx.service:
            fields["service"] = ctx.service
        if ctx.extra.get("incident_id"):
            fields["incident_id"] = str(ctx.extra["incident_id"])[:64]
    return fields


def structured_log(
    level: str,
    message: str,
    *,
    event: str | None = None,
    incident_id: str | None = None,
    **extra: Any,
) -> dict[str, Any]:
    """Build a redacted JSON log record and emit via stdlib logging."""
    payload = _base_fields()
    payload["level"] = level.upper()
    payload["msg"] = scrub_text(str(message))[:2000]
    if event:
        payload["event"] = event[:128]
    if incident_id:
        payload["incident_id"] = str(incident_id)[:64]
    if extra:
        payload["attrs"] = sanitize_attributes(dict(extra))
    line = json.dumps(payload, default=str, ensure_ascii=False)
    log_fn = getattr(_LOGGER, level.lower(), _LOGGER.info)
    log_fn(line)
    return payload


def configure_json_logging(*, stream=None) -> None:
    """Install a one-line JSON formatter on the aihub logger (idempotent-ish)."""
    handler = logging.StreamHandler(stream or sys.stderr)
    handler.setFormatter(logging.Formatter("%(message)s"))
    _LOGGER.handlers.clear()
    _LOGGER.addHandler(handler)
    _LOGGER.setLevel(logging.INFO)
    _LOGGER.propagate = False
