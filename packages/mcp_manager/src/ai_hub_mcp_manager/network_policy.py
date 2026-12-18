"""SSRF / URL policy for Streamable HTTP and SSE MCP endpoints."""

from __future__ import annotations

import ipaddress
import os
import socket
from urllib.parse import urlparse

from ai_hub_mcp_manager.errors import McpRuntimeError

_BLOCKED_HOSTS = frozenset({"metadata.google.internal", "metadata", "kubernetes.default"})


def validate_mcp_http_url(url: str, *, allow_private: bool = False) -> str:
    """Return normalized URL or raise McpRuntimeError."""
    raw = (url or "").strip()
    if not raw:
        raise McpRuntimeError("invalid_url", "empty MCP URL")
    parsed = urlparse(raw)
    if parsed.scheme not in {"http", "https"}:
        raise McpRuntimeError("invalid_url", f"unsupported scheme: {parsed.scheme!r}")
    if not parsed.hostname:
        raise McpRuntimeError("invalid_url", "missing hostname")
    host = parsed.hostname.lower()
    if host in _BLOCKED_HOSTS:
        raise McpRuntimeError("ssrf_blocked", f"blocked host: {host}")
    # Query-string tokens are forbidden
    if parsed.query and any(
        k.lower() in {"access_token", "token", "api_key", "password"}
        for k in (p.split("=")[0] for p in parsed.query.split("&") if p)
    ):
        raise McpRuntimeError("invalid_url", "credentials must not appear in query string")

    if allow_private or os.getenv("AIHUB_MCP_ALLOW_PRIVATE", "").strip() in {"1", "true", "yes"}:
        return raw

    try:
        infos = socket.getaddrinfo(host, parsed.port or (443 if parsed.scheme == "https" else 80))
    except socket.gaierror as exc:
        raise McpRuntimeError("dns_failed", f"cannot resolve {host}: {exc}") from exc

    for info in infos:
        ip_s = info[4][0]
        try:
            ip = ipaddress.ip_address(ip_s)
        except ValueError:
            continue
        if (
            ip.is_private
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_reserved
            or ip.is_multicast
            or ip.is_unspecified
        ):
            raise McpRuntimeError(
                "ssrf_blocked",
                f"private/reserved address not allowed for MCP HTTP: {ip}",
                details={"host": host},
            )
    return raw
