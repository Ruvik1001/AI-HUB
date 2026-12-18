"""Request correlation, trace context, RED metrics, security headers."""

from __future__ import annotations

import time

from ai_hub_core.observability.context import (
    HEADER_CORRELATION,
    HEADER_DEPLOYMENT,
    HEADER_TRACE_ID,
    attach_context,
    deployment_version,
    extract_from_headers,
    reset_context,
)
from ai_hub_core.observability.metrics import record_http
from ai_hub_core.observability.tracing import end_span, start_span
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response


def _route_class(path: str) -> str:
    p = path or "/"
    if p.startswith("/api/v1/chat"):
        return "chat"
    if p.startswith("/api/v1/tasks"):
        return "tasks"
    if p.startswith("/api/v1/mcp"):
        return "mcp"
    if p.startswith("/api/v1/artifacts"):
        return "artifacts"
    if p.startswith("/api/v1/integrations"):
        return "integrations"
    if p.startswith("/api/v1/ops"):
        return "ops"
    if p in {"/health", "/livez", "/readyz", "/startup", "/startupz", "/metrics"}:
        return "health"
    if p.startswith("/api/"):
        return "api_other"
    return "other"


class CorrelationMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:
        ctx = extract_from_headers(request.headers)
        ctx.service = "api"
        ctx.actor_type = "user"
        if not ctx.correlation_id:
            ctx.correlation_id = ctx.trace_id[:16]
        token = attach_context(ctx)
        request.state.correlation_id = ctx.correlation_id
        request.state.trace_id = ctx.trace_id
        request.state.trace_ctx = ctx
        started = time.time()
        span = start_span("http.request", route_class=_route_class(request.url.path), method=request.method)
        status_code = 500
        try:
            response = await call_next(request)
            status_code = response.status_code
        except Exception:
            end_span(span, status="error")
            reset_context(token)
            raise
        latency_ms = (time.time() - started) * 1000
        record_http(
            method=request.method,
            route_class=_route_class(request.url.path),
            status_code=status_code,
            latency_ms=latency_ms,
            service="api",
        )
        end_span(span, status="ok" if status_code < 500 else "error")
        response.headers[HEADER_CORRELATION] = ctx.correlation_id or ctx.trace_id[:16]
        response.headers[HEADER_TRACE_ID] = ctx.trace_id
        response.headers[HEADER_DEPLOYMENT] = deployment_version()
        response.headers["X-Response-Time-Ms"] = str(int(latency_ms))
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Frame-Options"] = "DENY"
        # Keep legacy header
        response.headers["X-Correlation-ID"] = ctx.correlation_id or ctx.trace_id[:16]
        reset_context(token)
        return response
