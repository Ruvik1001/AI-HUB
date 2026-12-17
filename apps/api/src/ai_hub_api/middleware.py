"""Request correlation + security headers."""

from __future__ import annotations

import time
import uuid

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response


class CorrelationMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:
        cid = request.headers.get("x-correlation-id") or uuid.uuid4().hex[:16]
        request.state.correlation_id = cid
        started = time.time()
        response = await call_next(request)
        response.headers["X-Correlation-ID"] = cid
        response.headers["X-Response-Time-Ms"] = str(int((time.time() - started) * 1000))
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Frame-Options"] = "DENY"
        return response
