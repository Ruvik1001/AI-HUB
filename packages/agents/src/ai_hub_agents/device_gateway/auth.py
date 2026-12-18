"""Device credential hashing, rotation, nonce replay protection, rate limits."""

from __future__ import annotations

import hashlib
import hmac
import secrets
import threading
import time
from collections import defaultdict, deque


def hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def mint_device_token() -> str:
    return secrets.token_urlsafe(32)


def mint_pairing_code() -> str:
    # Short human-enterable; not a long-lived secret
    return secrets.token_hex(4).upper()


def constant_time_token_match(raw: str, token_hash: str) -> bool:
    return hmac.compare_digest(hash_token(raw), token_hash)


class NonceStore:
    """Reject replayed nonces within TTL."""

    def __init__(self, ttl_sec: float = 300.0) -> None:
        self.ttl_sec = ttl_sec
        self._lock = threading.Lock()
        self._seen: dict[str, float] = {}

    def check_and_remember(self, device_id: str, nonce: str | None) -> bool:
        """Return True if nonce is fresh (or absent for heartbeat without nonce)."""
        if not nonce:
            return True
        key = f"{device_id}:{nonce}"
        now = time.time()
        with self._lock:
            self._purge(now)
            if key in self._seen:
                return False
            self._seen[key] = now + self.ttl_sec
            return True

    def _purge(self, now: float) -> None:
        dead = [k for k, exp in self._seen.items() if exp < now]
        for k in dead:
            del self._seen[k]


class RateLimiter:
    """Simple sliding-window rate limit per device / IP key."""

    def __init__(self, *, max_events: int = 60, window_sec: float = 60.0) -> None:
        self.max_events = max_events
        self.window_sec = window_sec
        self._lock = threading.Lock()
        self._events: dict[str, deque[float]] = defaultdict(deque)

    def allow(self, key: str) -> bool:
        now = time.time()
        with self._lock:
            q = self._events[key]
            while q and q[0] < now - self.window_sec:
                q.popleft()
            if len(q) >= self.max_events:
                return False
            q.append(now)
            return True
