"""Short-lived HMAC tokens for loopback Runtime API (IDE / allowed clients)."""

from __future__ import annotations

import hashlib
import hmac
import secrets
import time
from dataclasses import dataclass


@dataclass
class RuntimeToken:
    token: str
    scope: str
    expires_at: float
    origin: str
    nonce: str

    def expired(self, now: float | None = None) -> bool:
        return (now if now is not None else time.time()) >= self.expires_at


def ensure_secret(secret: str | None, *, persist_path: str | None = None) -> str:
    """Use configured secret or generate+persist a local one (not for LAN sharing)."""
    if secret and len(secret) >= 16:
        return secret
    if persist_path:
        from pathlib import Path

        p = Path(persist_path)
        if p.is_file():
            existing = p.read_text(encoding="utf-8").strip()
            if len(existing) >= 16:
                return existing
        p.parent.mkdir(parents=True, exist_ok=True)
        generated = secrets.token_urlsafe(32)
        p.write_text(generated, encoding="utf-8")
        try:
            p.chmod(0o600)
        except OSError:
            pass
        return generated
    return secrets.token_urlsafe(32)


def mint_token(
    *,
    secret: str,
    scope: str = "inference",
    ttl_seconds: int = 900,
    origin: str = "vscode-extension",
) -> RuntimeToken:
    if not secret or len(secret) < 16:
        raise ValueError("runtime secret too short")
    nonce = secrets.token_urlsafe(16)
    exp = int(time.time()) + max(60, min(int(ttl_seconds), 3600))
    body = f"{scope}|{exp}|{origin}|{nonce}"
    sig = hmac.new(secret.encode("utf-8"), body.encode("utf-8"), hashlib.sha256).hexdigest()
    token = f"lr1.{body}.{sig}"
    return RuntimeToken(token=token, scope=scope, expires_at=float(exp), origin=origin, nonce=nonce)


def verify_token(
    token: str,
    *,
    secret: str,
    expected_origin: str | None = None,
    required_scope: str | None = None,
    now: float | None = None,
    seen_nonces: set[str] | None = None,
) -> RuntimeToken:
    if not token.startswith("lr1."):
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
    if required_scope and scope not in {required_scope, "admin"}:
        raise PermissionError("scope_mismatch")
    if seen_nonces is not None:
        key = f"{nonce}:{exp_s}"
        if key in seen_nonces:
            raise PermissionError("replay_detected")
        seen_nonces.add(key)
    return RuntimeToken(token=token, scope=scope, expires_at=exp, origin=origin, nonce=nonce)
