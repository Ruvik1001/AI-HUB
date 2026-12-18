"""Short-lived scoped bridge tokens — localhost / origin binding helpers."""

from __future__ import annotations

import hashlib
import hmac
import os
import secrets
import time
from dataclasses import dataclass


@dataclass
class BridgeToken:
    token: str
    scope: str
    expires_at: float
    origin: str
    nonce: str

    def expired(self, now: float | None = None) -> bool:
        return (now if now is not None else time.time()) >= self.expires_at


def mint_bridge_token(
    *,
    secret: str,
    scope: str = "fs_read",
    ttl_seconds: int = 900,
    origin: str = "vscode-extension",
) -> BridgeToken:
    """Mint a scoped token. Secret should come from extension SecretStorage / env once."""
    if not secret or len(secret) < 16:
        raise ValueError("bridge secret too short")
    nonce = secrets.token_urlsafe(16)
    exp = int(time.time()) + max(60, min(int(ttl_seconds), 3600))
    body = f"{scope}|{exp}|{origin}|{nonce}"
    sig = hmac.new(secret.encode("utf-8"), body.encode("utf-8"), hashlib.sha256).hexdigest()
    token = f"v1.{body}.{sig}"
    return BridgeToken(token=token, scope=scope, expires_at=float(exp), origin=origin, nonce=nonce)


def verify_bridge_token(
    token: str,
    *,
    secret: str,
    expected_origin: str | None = None,
    required_scope: str | None = None,
    now: float | None = None,
    seen_nonces: set[str] | None = None,
) -> BridgeToken:
    """Verify HMAC, expiry, origin, scope; reject replay when nonce store provided."""
    if not token.startswith("v1."):
        raise PermissionError("invalid_token_format")
    try:
        _, body, sig = token.split(".", 2)
        scope, exp_s, origin, nonce = body.split("|", 3)
        exp = float(exp_s)
    except ValueError as exc:
        raise PermissionError("invalid_token_format") from exc
    expect = hmac.new(secret.encode("utf-8"), body.encode("utf-8"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expect, sig):
        raise PermissionError("invalid_token_signature")
    ts = now if now is not None else time.time()
    if ts >= exp:
        raise PermissionError("token_expired")
    if expected_origin and origin != expected_origin:
        raise PermissionError("origin_mismatch")
    if required_scope and scope != required_scope and scope != "fs_admin":
        raise PermissionError("scope_mismatch")
    if seen_nonces is not None:
        key = f"{nonce}:{exp_s}"
        if key in seen_nonces:
            raise PermissionError("replay_detected")
        seen_nonces.add(key)
    return BridgeToken(token=token, scope=scope, expires_at=exp, origin=origin, nonce=nonce)


def bind_localhost_only(host: str) -> None:
    """Refuse non-loopback binds for bridge HTTP listeners."""
    h = (host or "").strip().lower()
    if h not in {"127.0.0.1", "::1", "localhost"}:
        raise PermissionError("bridge_must_bind_localhost")


def default_bridge_secret() -> str:
    env = (os.getenv("AIHUB_BRIDGE_SECRET") or "").strip()
    if env:
        return env
    # Ephemeral process secret — not for multi-process without shared secret
    return secrets.token_urlsafe(32)
