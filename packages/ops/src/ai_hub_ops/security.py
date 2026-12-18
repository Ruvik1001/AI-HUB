"""Signatures, replay, rate limits, dead-letter for ops webhooks."""

from __future__ import annotations

import hashlib
import hmac
import time
from collections import defaultdict, deque
from dataclasses import dataclass, field
from typing import Any

from ai_hub_integrations.webhook_security import github_signature_ok, replay_too_old


@dataclass
class RateLimiter:
    max_events: int = 60
    window_sec: float = 60.0
    _hits: dict[str, deque[float]] = field(default_factory=lambda: defaultdict(deque))

    def allow(self, key: str, *, now: float | None = None) -> bool:
        t = now if now is not None else time.time()
        q = self._hits[key]
        while q and t - q[0] > self.window_sec:
            q.popleft()
        if len(q) >= self.max_events:
            return False
        q.append(t)
        return True


@dataclass
class DeadLetter:
    items: list[dict[str, Any]] = field(default_factory=list)
    max_size: int = 500

    def push(self, *, reason: str, delivery_id: str, source: str, meta: dict[str, Any] | None = None) -> None:
        self.items.append(
            {
                "reason": reason,
                "delivery_id": delivery_id,
                "source": source,
                "at": time.time(),
                "meta": meta or {},
            }
        )
        if len(self.items) > self.max_size:
            self.items = self.items[-self.max_size :]


SEEN_DELIVERIES: set[str] = set()
RATE = RateLimiter()
DLQ = DeadLetter()


def delivery_key(source: str, delivery_id: str) -> str:
    return hashlib.sha256(f"{source}:{delivery_id}".encode()).hexdigest()


def check_and_mark_delivery(source: str, delivery_id: str) -> bool:
    """Return True if new; False if duplicate (replay)."""
    key = delivery_key(source, delivery_id)
    if key in SEEN_DELIVERIES:
        return False
    SEEN_DELIVERIES.add(key)
    if len(SEEN_DELIVERIES) > 50_000:
        # crude trim
        SEEN_DELIVERIES.clear()
    return True


def verify_ops_webhook(
    *,
    source: str,
    headers: dict[str, str],
    body: bytes,
    secret: str,
    timestamp_sec: float | None = None,
) -> tuple[bool, str]:
    if replay_too_old(timestamp_sec=timestamp_sec):
        return False, "replay_too_old"
    src = source.lower()
    if src in {"github_actions", "github"}:
        sig = headers.get("X-Hub-Signature-256") or headers.get("x-hub-signature-256") or ""
        if secret in {"", "mock"} and not sig:
            return True, "ok_mock"
        if not github_signature_ok(body=body, signature_header=sig, secret=secret):
            return False, "bad_signature"
        return True, "ok"
    if src == "sentry":
        # Sentry uses sentry-hook-signature (simplified HMAC hex)
        sig = headers.get("Sentry-Hook-Signature") or headers.get("sentry-hook-signature") or ""
        if secret in {"", "mock"} and not sig:
            return True, "ok_mock"
        expect = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expect, sig.strip()):
            return False, "bad_signature"
        return True, "ok"
    if src in {"alertmanager", "otel", "gitlab_ci", "simulation"}:
        # Shared bearer or HMAC optional
        token = headers.get("X-Hub-Ops-Token") or headers.get("Authorization") or ""
        if secret in {"", "mock"}:
            return True, "ok_mock"
        if token.replace("Bearer ", "").strip() != secret:
            return False, "bad_token"
        return True, "ok"
    return False, "unknown_source"
