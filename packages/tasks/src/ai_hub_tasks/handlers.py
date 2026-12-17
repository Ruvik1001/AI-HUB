"""Registered task handlers — COMPLETED only after real work."""

from __future__ import annotations

import urllib.error
import urllib.request
from collections.abc import Awaitable, Callable
from typing import Any

HandlerFn = Callable[[dict[str, Any]], Awaitable[dict[str, Any]] | dict[str, Any]]


async def handle_echo(payload: dict[str, Any]) -> dict[str, Any]:
    """Verifiable no-op-with-output: returns the message (real handler, not silent)."""
    msg = str(payload.get("message") or payload.get("title") or "ok")
    return {"ok": True, "echo": msg, "bytes": len(msg.encode("utf-8"))}


async def handle_http_health(payload: dict[str, Any]) -> dict[str, Any]:
    """GET a URL and record status code (SSRF-safe: only allowlisted hosts)."""
    url = str(payload.get("url") or "").strip()
    allow = payload.get("allow_hosts") or ["127.0.0.1", "localhost"]
    from urllib.parse import urlparse

    host = (urlparse(url).hostname or "").lower()
    if not url.startswith(("http://", "https://")) or host not in {h.lower() for h in allow}:
        return {"ok": False, "error": "url_not_allowlisted", "host": host}
    try:
        req = urllib.request.Request(url, method="GET")
        with urllib.request.urlopen(req, timeout=float(payload.get("timeout") or 5)) as resp:
            code = getattr(resp, "status", 200)
            body = resp.read(2000)
        return {"ok": True, "status_code": code, "body_preview": body.decode("utf-8", "replace")[:500]}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": str(exc)}


async def handle_fail(payload: dict[str, Any]) -> dict[str, Any]:
    _ = payload
    return {"ok": False, "error": "forced_fail"}


HANDLERS: dict[str, HandlerFn] = {
    "echo": handle_echo,
    "http_health": handle_http_health,
    "fail": handle_fail,
}


def resolve_handler(name: str | None) -> tuple[str | None, HandlerFn | None]:
    """Return (name, fn) or (None, None) if unknown — caller must FAIL not COMPLETE."""
    if not name:
        return None, None
    fn = HANDLERS.get(name)
    if not fn:
        return name, None
    return name, fn


async def run_handler(name: str | None, payload: dict[str, Any]) -> dict[str, Any]:
    resolved, fn = resolve_handler(name)
    if not resolved or fn is None:
        return {
            "ok": False,
            "error": "unknown_or_missing_handler",
            "handler": name,
            "registered": sorted(HANDLERS),
        }
    result = fn(payload)
    if hasattr(result, "__await__"):
        result = await result  # type: ignore[misc]
    assert isinstance(result, dict)
    result.setdefault("handler", resolved)
    return result
