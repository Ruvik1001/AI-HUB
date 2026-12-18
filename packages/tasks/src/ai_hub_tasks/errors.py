"""Retryable vs terminal task errors."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

RETRYABLE_CODES = frozenset(
    {
        "transient",
        "timeout",
        "rate_limited",
        "429",
        "502",
        "503",
        "504",
        "broker_unavailable",
        "db_unavailable",
        "lease_lost",
        "provider_5xx",
    }
)

TERMINAL_CODES = frozenset(
    {
        "validation",
        "policy_denied",
        "authz_denied",
        "unknown_or_missing_handler",
        "forced_fail",
        "url_not_allowlisted",
        "max_attempts_exceeded",
        "deadline_exceeded",
        "cancelled",
        "poison",
    }
)


@dataclass(frozen=True)
class ClassifiedError:
    code: str
    retryable: bool
    detail: str = ""
    http_status: int | None = None


def classify_result(result: dict[str, Any] | None) -> ClassifiedError:
    r = result or {}
    if r.get("ok") is True:
        return ClassifiedError(code="ok", retryable=False)
    if "retryable" in r:
        code = str(r.get("error") or r.get("code") or "transient")
        return ClassifiedError(code=code, retryable=bool(r["retryable"]), detail=str(r.get("detail") or ""))
    code = str(r.get("error") or r.get("code") or "unknown")
    low = code.lower()
    http = r.get("http_status") or r.get("status_code")
    try:
        http_i = int(http) if http is not None else None
    except (TypeError, ValueError):
        http_i = None
    if http_i == 429 or "429" in low or "rate" in low:
        return ClassifiedError(code="rate_limited", retryable=True, http_status=http_i, detail=code)
    if http_i is not None and 500 <= http_i <= 599:
        return ClassifiedError(code="provider_5xx", retryable=True, http_status=http_i, detail=code)
    if any(t in low for t in TERMINAL_CODES) or low in TERMINAL_CODES:
        return ClassifiedError(code=low if low in TERMINAL_CODES else "validation", retryable=False, detail=code)
    if any(t in low for t in ("timeout", "temporar", "unavailable", "connection", "reset")):
        return ClassifiedError(code="transient", retryable=True, detail=code)
    # Default: terminal — avoid infinite retries on unknown failures
    return ClassifiedError(code=code[:80], retryable=False, detail=str(r.get("detail") or ""))
