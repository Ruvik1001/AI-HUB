"""Auth, Origin/CSRF-style checks, rate limit, body size — loopback only."""

from __future__ import annotations

from typing import Callable

from fastapi import HTTPException, Request
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse, Response

from ai_hub_core.rate_limit import check_rate_limit
from ai_hub_local_runtime.auth import verify_token


PUBLIC_PATHS = frozenset({"/health", "/ready", "/v1/version", "/v1/auth/token"})


class SecurityMiddleware(BaseHTTPMiddleware):
    def __init__(
        self,
        app,
        *,
        secret: str,
        allowed_origins: list[str],
        max_body_bytes: int,
        rate_limit_per_min: int,
        seen_nonces: set[str],
    ) -> None:
        super().__init__(app)
        self.secret = secret
        self.allowed_origins = allowed_origins
        self.max_body_bytes = max_body_bytes
        self.rate_limit_per_min = rate_limit_per_min
        self.seen_nonces = seen_nonces

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        path = request.url.path
        # Body size
        cl = request.headers.get("content-length")
        if cl and cl.isdigit() and int(cl) > self.max_body_bytes:
            return JSONResponse({"error": "payload_too_large"}, status_code=413)

        # Rate-limit all paths (including bootstrap token mint)
        allowed, _ = check_rate_limit(
            f"lr:{request.client.host if request.client else 'local'}:{path}",
            limit=self.rate_limit_per_min,
            window_sec=60,
        )
        if not allowed:
            return JSONResponse({"error": "rate_limited"}, status_code=429)

        if path not in PUBLIC_PATHS:
            origin = request.headers.get("origin") or request.headers.get("x-aihub-origin") or ""
            if origin and not _origin_allowed(origin, self.allowed_origins):
                return JSONResponse({"error": "origin_forbidden"}, status_code=403)
            # CSRF-style: mutating methods require Origin or custom header from IDE
            if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
                if not origin and not request.headers.get("x-aihub-client"):
                    return JSONResponse({"error": "missing_origin_or_client_header"}, status_code=403)

            auth = request.headers.get("authorization") or ""
            token = ""
            if auth.lower().startswith("bearer "):
                token = auth[7:].strip()
            if not token:
                token = request.headers.get("x-aihub-token") or ""
            if not token:
                return JSONResponse({"error": "auth_required"}, status_code=401)
            try:
                # Bearer tokens are reusable until expiry (loopback IDE sessions).
                # Nonce replay tracking is reserved for one-shot bootstrap flows.
                verify_token(token, secret=self.secret, seen_nonces=None)
            except PermissionError as exc:
                return JSONResponse({"error": str(exc)}, status_code=401)

        return await call_next(request)


def _origin_allowed(origin: str, allowed: list[str]) -> bool:
    o = origin.strip().lower()
    for a in allowed:
        al = a.strip().lower()
        if not al:
            continue
        if al.endswith(":") and o.startswith(al):
            return True
        if o == al or o.startswith(al):
            return True
    return False


def require_ready(state_flag: str = "ready"):
    async def _dep(request: Request) -> None:
        if not getattr(request.app.state, state_flag, False):
            raise HTTPException(status_code=503, detail="not_ready")

    return _dep
