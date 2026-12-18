"""Trace / job context propagation (W3C-compatible IDs; OTel optional)."""

from __future__ import annotations

import os
import uuid
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import Any, Mapping, MutableMapping

from ai_hub_core.observability.sanitize import sanitize_attributes

_CTX: ContextVar[TraceContext | None] = ContextVar("aihub_trace_ctx", default=None)

HEADER_TRACEPARENT = "traceparent"
HEADER_TRACE_ID = "x-trace-id"
HEADER_CORRELATION = "x-correlation-id"
HEADER_DEPLOYMENT = "x-deployment-version"


def new_trace_id() -> str:
    return uuid.uuid4().hex


def new_span_id() -> str:
    return uuid.uuid4().hex[:16]


def deployment_version() -> str:
    return (
        os.getenv("AIHUB_DEPLOYMENT_VERSION")
        or os.getenv("DEPLOYMENT_VERSION")
        or os.getenv("GIT_SHA")
        or "0.1.0-dev"
    )


@dataclass
class TraceContext:
    """Safe cross-process context — never carries prompts/secrets."""

    trace_id: str = field(default_factory=new_trace_id)
    span_id: str = field(default_factory=new_span_id)
    parent_span_id: str | None = None
    correlation_id: str | None = None
    job_id: str | None = None
    tenant_id: str | None = None  # hub_id — not a secret
    project_id: str | None = None
    actor_type: str | None = None  # user|system|worker|integration
    provider: str | None = None
    tool_name: str | None = None
    deployment_version: str = field(default_factory=deployment_version)
    service: str = "api"
    extra: dict[str, Any] = field(default_factory=dict)

    def child(self, *, name: str | None = None) -> TraceContext:
        return TraceContext(
            trace_id=self.trace_id,
            span_id=new_span_id(),
            parent_span_id=self.span_id,
            correlation_id=self.correlation_id or self.trace_id[:16],
            job_id=self.job_id,
            tenant_id=self.tenant_id,
            project_id=self.project_id,
            actor_type=self.actor_type,
            provider=self.provider,
            tool_name=self.tool_name or name,
            deployment_version=self.deployment_version,
            service=self.service,
            extra=dict(self.extra),
        )

    def to_public_dict(self) -> dict[str, Any]:
        data = {
            "trace_id": self.trace_id,
            "span_id": self.span_id,
            "parent_span_id": self.parent_span_id,
            "correlation_id": self.correlation_id or self.trace_id[:16],
            "job_id": self.job_id,
            "tenant_id": self.tenant_id,
            "project_id": self.project_id,
            "actor_type": self.actor_type,
            "provider": self.provider,
            "tool_name": self.tool_name,
            "deployment_version": self.deployment_version,
            "service": self.service,
        }
        return sanitize_attributes({k: v for k, v in data.items() if v is not None})

    def to_baggage(self) -> dict[str, str]:
        """ARQ/Redis-safe flat string map."""
        pub = self.to_public_dict()
        return {k: str(v) for k, v in pub.items() if v is not None}


def current_context() -> TraceContext | None:
    return _CTX.get()


def attach_context(ctx: TraceContext):
    return _CTX.set(ctx)


def reset_context(token) -> None:
    _CTX.reset(token)


def extract_from_headers(headers: Mapping[str, str]) -> TraceContext:
    lower = {str(k).lower(): str(v) for k, v in headers.items()}
    trace_id = lower.get(HEADER_TRACE_ID) or lower.get(HEADER_CORRELATION)
    # W3C traceparent: version-traceid-spanid-flags
    tp = lower.get(HEADER_TRACEPARENT)
    span_id = None
    if tp and "-" in tp:
        parts = tp.split("-")
        if len(parts) >= 3 and len(parts[1]) >= 16:
            trace_id = parts[1]
            span_id = parts[2][:16]
    ctx = TraceContext(
        trace_id=trace_id or new_trace_id(),
        span_id=span_id or new_span_id(),
        correlation_id=lower.get(HEADER_CORRELATION) or (trace_id[:16] if trace_id else None),
        deployment_version=lower.get(HEADER_DEPLOYMENT) or deployment_version(),
    )
    return ctx


def inject_headers(headers: MutableMapping[str, str], ctx: TraceContext | None = None) -> None:
    c = ctx or current_context() or TraceContext()
    headers[HEADER_TRACE_ID] = c.trace_id
    headers[HEADER_CORRELATION] = c.correlation_id or c.trace_id[:16]
    headers[HEADER_DEPLOYMENT] = c.deployment_version
    headers[HEADER_TRACEPARENT] = f"00-{c.trace_id.zfill(32)[:32]}-{c.span_id.zfill(16)[:16]}-01"


def extract_from_mapping(data: Mapping[str, Any] | None) -> TraceContext:
    d = dict(data or {})
    return TraceContext(
        trace_id=str(d.get("trace_id") or new_trace_id()),
        span_id=str(d.get("span_id") or new_span_id()),
        parent_span_id=str(d["parent_span_id"]) if d.get("parent_span_id") else None,
        correlation_id=str(d["correlation_id"]) if d.get("correlation_id") else None,
        job_id=str(d["job_id"]) if d.get("job_id") else None,
        tenant_id=str(d["tenant_id"]) if d.get("tenant_id") else None,
        project_id=str(d["project_id"]) if d.get("project_id") else None,
        actor_type=str(d["actor_type"]) if d.get("actor_type") else None,
        provider=str(d["provider"]) if d.get("provider") else None,
        tool_name=str(d["tool_name"]) if d.get("tool_name") else None,
        deployment_version=str(d.get("deployment_version") or deployment_version()),
        service=str(d.get("service") or "worker"),
    )


def inject_mapping(target: MutableMapping[str, Any], ctx: TraceContext | None = None) -> None:
    c = ctx or current_context() or TraceContext()
    target.update(c.to_baggage())


def bind_job(
    *,
    job_id: str,
    tenant_id: str,
    project_id: str | None = None,
    actor_type: str = "worker",
    service: str = "worker",
    parent: TraceContext | None = None,
) -> TraceContext:
    base = parent or current_context() or TraceContext()
    ctx = base.child()
    ctx.job_id = job_id
    ctx.tenant_id = tenant_id
    ctx.project_id = project_id
    ctx.actor_type = actor_type
    ctx.service = service
    return ctx
