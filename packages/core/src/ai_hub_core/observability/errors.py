"""User-visible errors vs operator diagnostics — never mix secrets into user payloads."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from ai_hub_core.observability.context import current_context, deployment_version
from ai_hub_core.observability.sanitize import sanitize_attributes, scrub_text


@dataclass
class UserVisibleError:
    code: str
    message: str
    http_status: int = 400
    correlation_id: str | None = None
    trace_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        ctx = current_context()
        return {
            "error": self.code,
            "message": scrub_text(self.message, max_len=240),
            "correlation_id": self.correlation_id
            or (ctx.correlation_id if ctx else None)
            or (ctx.trace_id[:16] if ctx else None),
            "trace_id": self.trace_id or (ctx.trace_id if ctx else None),
        }


@dataclass
class OperatorDiagnostic:
    code: str
    detail: str
    attrs: dict[str, Any] = field(default_factory=dict)
    deployment_version: str = field(default_factory=deployment_version)

    def to_dict(self) -> dict[str, Any]:
        ctx = current_context()
        base = {
            "code": self.code,
            "detail": scrub_text(self.detail, max_len=500),
            "deployment_version": self.deployment_version,
            "trace_id": ctx.trace_id if ctx else None,
            "job_id": ctx.job_id if ctx else None,
            "tenant_id": ctx.tenant_id if ctx else None,
        }
        base.update(sanitize_attributes(self.attrs))
        return base


def sanitize_error(
    exc: BaseException,
    *,
    user_code: str = "internal_error",
    user_message: str = "Something went wrong. Retry or contact support with the correlation id.",
    http_status: int = 500,
) -> tuple[UserVisibleError, OperatorDiagnostic]:
    ctx = current_context()
    user = UserVisibleError(
        code=user_code,
        message=user_message,
        http_status=http_status,
        correlation_id=ctx.correlation_id if ctx else None,
        trace_id=ctx.trace_id if ctx else None,
    )
    op = OperatorDiagnostic(
        code=type(exc).__name__,
        detail=scrub_text(str(exc), max_len=500),
        attrs={"exception_type": type(exc).__name__},
    )
    return user, op
