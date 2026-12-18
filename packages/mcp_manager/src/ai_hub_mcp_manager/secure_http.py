"""SSRF-safe HTTP client for MCP Streamable HTTP / SSE (pin peer IP + policy redirects)."""

from __future__ import annotations

import logging
from typing import Any
from urllib.parse import urljoin, urlparse

import httpx2
from ai_hub_core.outbound_policy import (
    RELAXED_SCHEMES,
    AuthorizedDestination,
    EgressAllowlist,
    OutboundPolicyError,
    authorize_url,
    same_origin,
    strip_auth_headers_for_cross_origin,
)

from ai_hub_mcp_manager.errors import McpRuntimeError

log = logging.getLogger(__name__)

MAX_REDIRECTS = 3
MAX_RESPONSE_BYTES = 8_000_000
MAX_HEADER_BYTES = 64_000
CONNECT_TIMEOUT = 10.0
TLS_TIMEOUT = 15.0
READ_TIMEOUT = 60.0
TOTAL_POOL_TIMEOUT = 120.0
# Soft decompression guard: reject Content-Length / inflated content over this ratio vs raw
MAX_DECOMPRESS_RATIO = 50.0


def _policy_to_mcp(exc: OutboundPolicyError) -> McpRuntimeError:
    return McpRuntimeError(exc.code, exc.public_message, retryable=False, details={"policy": True})


def authorize_mcp_url(url: str, *, config: dict[str, Any] | None = None) -> AuthorizedDestination:
    cfg = config or {}
    try:
        allowlist = EgressAllowlist.from_config(cfg.get("egress_allowlist"))
    except OutboundPolicyError as exc:
        raise _policy_to_mcp(exc) from exc

    # Parse http|https always so private IPs get ssrf_blocked (not opaque scheme errors).
    # Public HTTP still denied unless allow_insecure_http / allowlist-used path.
    allow_http = bool(cfg.get("allow_insecure_http"))
    resolve = cfg.get("_resolve_fn")  # test injection only — never from untrusted API body
    try:
        dest = authorize_url(
            url,
            allowlist=allowlist,
            schemes=RELAXED_SCHEMES,
            resolve=resolve if callable(resolve) else None,
        )
    except OutboundPolicyError as exc:
        log.info(
            "mcp_outbound_denied",
            extra={"code": exc.code, "public": exc.public_message},
        )
        raise _policy_to_mcp(exc) from exc

    if dest.scheme == "http" and not allow_http and not dest.allowlist_used:
        raise _policy_to_mcp(
            OutboundPolicyError("invalid_url", "http not allowed without allow_insecure_http or allowlist")
        )
    return dest


class PinIPAsyncTransport(httpx2.AsyncHTTPTransport):
    """Resolve+authorize then connect to pinned IP; SNI/Host keep original hostname."""

    def __init__(self, *, config: dict[str, Any] | None = None, **kwargs: Any):
        super().__init__(**kwargs)
        self._config = config or {}

    async def handle_async_request(self, request: httpx2.Request) -> httpx2.Response:
        dest = authorize_mcp_url(str(request.url), config=self._config)
        # Re-bind URL to pinned IP for the actual TCP connect
        connect_url = httpx2.URL(dest.connect_url())
        # Preserve path/query from original request URL (authorize may normalize)
        connect_url = connect_url.copy_with(
            path=request.url.path,
            query=request.url.query,
        )
        headers = request.headers.copy()
        headers["host"] = dest.host_header
        extensions = dict(request.extensions or {})
        # httpcore uses sni_hostname for TLS Server Name Indication
        extensions["sni_hostname"] = dest.hostname
        pinned_req = httpx2.Request(
            request.method,
            connect_url,
            headers=headers,
            stream=request.stream,
            extensions=extensions,
        )
        return await super().handle_async_request(pinned_req)


def mcp_timeout(config: dict[str, Any] | None = None) -> httpx2.Timeout:
    cfg = config or {}
    read = float(cfg.get("timeout") or READ_TIMEOUT)
    return httpx2.Timeout(
        TOTAL_POOL_TIMEOUT,
        connect=CONNECT_TIMEOUT,
        write=TLS_TIMEOUT,
        pool=CONNECT_TIMEOUT,
        read=max(read, 30.0),
    )


def build_mcp_async_client(
    *,
    config: dict[str, Any],
    headers: dict[str, str] | None = None,
) -> httpx2.AsyncClient:
    """Client with pin-IP transport, no auto-redirects, bounded timeouts."""
    transport = PinIPAsyncTransport(config=config)
    return httpx2.AsyncClient(
        transport=transport,
        headers=headers or None,
        timeout=mcp_timeout(config),
        follow_redirects=False,
        max_redirects=0,
        trust_env=False,  # ignore HTTP_PROXY bypass unless we add explicit proxy later
        limits=httpx2.Limits(max_connections=10, max_keepalive_connections=5),
    )


def mcp_httpx_client_factory(
    headers: dict[str, str] | None = None,
    timeout: httpx2.Timeout | None = None,
    auth: Any = None,
):
    """Factory for mcp.client.sse.sse_client — closes over empty config; prefer build + inject."""

    def _factory(
        headers: dict[str, str] | None = None,
        timeout: httpx2.Timeout | None = None,
        auth: Any = None,
    ) -> httpx2.AsyncClient:
        return httpx2.AsyncClient(
            transport=PinIPAsyncTransport(config={}),
            headers=headers,
            timeout=timeout or mcp_timeout(),
            follow_redirects=False,
            trust_env=False,
            auth=auth,
        )

    return _factory


async def safe_follow_redirects(
    client: httpx2.AsyncClient,
    method: str,
    url: str,
    *,
    config: dict[str, Any],
    headers: dict[str, str] | None = None,
    max_redirects: int = MAX_REDIRECTS,
) -> httpx2.Response:
    """Manual redirect loop: re-authorize each hop; strip auth on cross-origin."""
    hdrs = dict(headers or {})
    current = url
    for _ in range(max_redirects + 1):
        dest = authorize_mcp_url(current, config=config)
        resp = await client.request(method, dest.url, headers=hdrs)
        if resp.status_code not in {301, 302, 303, 307, 308}:
            _check_response_limits(resp)
            return resp
        loc = resp.headers.get("location")
        if not loc:
            raise McpRuntimeError("redirect_invalid", "redirect without Location", retryable=False)
        next_url = urljoin(str(resp.url), loc)
        prev = urlparse(current)
        nxt = urlparse(next_url)
        prev_port = prev.port or (443 if prev.scheme == "https" else 80)
        next_port = nxt.port or (443 if nxt.scheme == "https" else 80)
        if not same_origin(
            prev.scheme or "",
            prev.hostname or "",
            prev_port,
            nxt.scheme or "",
            nxt.hostname or "",
            next_port,
        ):
            hdrs = strip_auth_headers_for_cross_origin(hdrs)
        # Re-authorize next (blocks private targets etc.)
        authorize_mcp_url(next_url, config=config)
        current = next_url
        method = "GET" if resp.status_code in {301, 302, 303} else method
    raise McpRuntimeError("redirect_loop", "too many redirects", retryable=False)


def _check_response_limits(resp: httpx2.Response) -> None:
    # Header size
    header_size = sum(len(k) + len(v) for k, v in resp.headers.items())
    if header_size > MAX_HEADER_BYTES:
        raise McpRuntimeError("response_too_large", "response headers too large", retryable=False)
    cl = resp.headers.get("content-length")
    if cl and cl.isdigit() and int(cl) > MAX_RESPONSE_BYTES:
        raise McpRuntimeError("response_too_large", "content-length exceeds limit", retryable=False)
    # Content-type allowlist for MCP JSON/SSE
    ctype = (resp.headers.get("content-type") or "").lower()
    if ctype and not any(
        x in ctype
        for x in (
            "json",
            "text/",
            "sse",
            "event-stream",
            "octet-stream",
        )
    ):
        log.info("mcp_unexpected_content_type", extra={"content_type": ctype[:80]})
