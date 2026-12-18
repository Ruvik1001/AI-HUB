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
    return {"ok": False, "error": "forced_fail", "retryable": False}


async def handle_transient(payload: dict[str, Any]) -> dict[str, Any]:
    """Simulates 429/5xx — retryable until caller flips succeed_after_attempt."""
    attempt = int(payload.get("attempt_hint") or 0)
    succeed_after = payload.get("succeed_after_attempt")
    if succeed_after is not None and attempt >= int(succeed_after):
        return {"ok": True, "recovered": True}
    code = str(payload.get("error_code") or "429")
    return {
        "ok": False,
        "error": "rate_limited" if code == "429" else "provider_5xx",
        "http_status": int(code) if code.isdigit() else 503,
        "retryable": True,
    }


async def handle_poison(payload: dict[str, Any]) -> dict[str, Any]:
    """Always fails terminal — must not block the queue (other jobs continue)."""
    _ = payload
    return {"ok": False, "error": "poison", "retryable": False}


async def handle_cancel_aware(payload: dict[str, Any]) -> dict[str, Any]:
    if payload.get("_cancel_requested"):
        return {"ok": False, "error": "cancelled", "retryable": False, "cancel_honored": True}
    return {"ok": True, "echo": str(payload.get("message") or "ok")}


async def handle_github_issue_draft_pr(payload: dict[str, Any]) -> dict[str, Any]:
    """Issue → pinned SHA branch → triage note commit → **draft** PR (no merge).

    Lazy-imports integrations to avoid a hard package cycle at import time.
    Never reports success when the workflow returns ``ok=False``.
    """
    from ai_hub_integrations.github_workflow import run_issue_to_draft_pr

    owner = str(payload.get("owner") or "").strip()
    repo = str(payload.get("repo") or "").strip()
    issue_number = int(payload.get("issue_number") or 0)
    if not owner or not repo or not issue_number:
        return {"ok": False, "error": "owner_repo_issue_required", "retryable": False}

    mock_flag = payload.get("mock")
    mock: bool | None
    if mock_flag is None:
        mock = None
    else:
        mock = bool(mock_flag)

    result = await run_issue_to_draft_pr(
        owner=owner,
        repo=repo,
        issue_number=issue_number,
        issue_title=str(payload.get("issue_title") or payload.get("title") or f"Issue {issue_number}"),
        issue_body=str(payload.get("issue_body") or ""),
        base_branch=str(payload.get("base") or "main"),
        access_token=str(payload.get("access_token") or "") or None,
        mock=mock,
    )
    if not result.ok:
        return {
            "ok": False,
            "error": result.error or "github_workflow_failed",
            "retryable": (result.error or "").startswith("http_") or result.error == "http_error:TimeoutException",
            "data": result.data,
            "mock": result.mock,
        }
    data = dict(result.data)
    # Honesty: isolated tests are not executed in this handler yet
    data.setdefault("tests_run", False)
    data.setdefault("merged", False)
    data.setdefault("draft", True)
    return {
        "ok": True,
        "mock": result.mock,
        "pr_or_artifact": data,
        **{k: v for k, v in data.items() if k not in {"audit"}},
        "audit": data.get("audit"),
    }


HANDLERS: dict[str, HandlerFn] = {
    "echo": handle_echo,
    "http_health": handle_http_health,
    "fail": handle_fail,
    "transient": handle_transient,
    "poison": handle_poison,
    "cancel_aware": handle_cancel_aware,
    "github_issue_draft_pr": handle_github_issue_draft_pr,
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
