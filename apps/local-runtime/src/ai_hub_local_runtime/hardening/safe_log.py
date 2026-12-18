"""Structured logging helpers — correlation IDs without secret/prompt leakage."""

from __future__ import annotations

import logging
import re
from typing import Any

_SECRET_KEYS = re.compile(
    r"(password|secret|token|api[_-]?key|authorization|credential|cookie|pairing)",
    re.I,
)
_REDACT = "***"


def redact_value(key: str, value: Any) -> Any:
    if _SECRET_KEYS.search(key or ""):
        return _REDACT
    if isinstance(value, str) and len(value) > 512 and key in {"content", "prompt", "messages", "input"}:
        return f"<redacted:{len(value)} chars>"
    return value


def safe_extra(**fields: Any) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, v in fields.items():
        if isinstance(v, dict):
            out[k] = {sk: redact_value(sk, sv) for sk, sv in v.items()}
        elif isinstance(v, list) and k in {"messages", "prompt"}:
            out[k] = f"<redacted:{len(v)} items>"
        else:
            out[k] = redact_value(k, v)
    return out


def log_event(
    logger: logging.Logger,
    level: int,
    msg: str,
    *,
    correlation_id: str | None = None,
    task_id: str | None = None,
    **fields: Any,
) -> None:
    extra = safe_extra(
        correlation_id=correlation_id,
        task_id=task_id,
        **{k: v for k, v in fields.items() if k not in {"correlation_id", "task_id"}},
    )
    # Flatten into message for stdlib loggers without adapters
    bits = [msg]
    for k, v in extra.items():
        if v is None:
            continue
        bits.append(f"{k}={v}")
    logger.log(level, " ".join(bits))
