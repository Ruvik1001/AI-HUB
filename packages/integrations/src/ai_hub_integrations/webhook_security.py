"""Webhook signature validation + replay / idempotency helpers."""

from __future__ import annotations

import hashlib
import hmac
import time
from typing import Any


def github_signature_ok(*, body: bytes, signature_header: str, secret: str) -> bool:
    """Validate X-Hub-Signature-256: sha256=<hex>."""
    if not secret or not signature_header:
        return False
    expected = "sha256=" + hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature_header.strip())


def linear_signature_ok(*, body: bytes, signature_header: str, secret: str) -> bool:
    if not secret or not signature_header:
        return False
    digest = hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(digest, signature_header.strip())


def replay_too_old(*, timestamp_sec: float | None, max_age_sec: float = 300.0, now: float | None = None) -> bool:
    if timestamp_sec is None:
        return False
    t = now if now is not None else time.time()
    return abs(t - float(timestamp_sec)) > max_age_sec


def delivery_fingerprint(provider: str, delivery_id: str) -> str:
    raw = f"{provider}:{delivery_id}".encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def idempotency_key_for_item(provider: str, external_id: str, kind: str) -> str:
    return hashlib.sha256(f"{provider}:{kind}:{external_id}".encode()).hexdigest()[:40]
