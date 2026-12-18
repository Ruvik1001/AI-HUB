"""Encrypted-at-rest token vault adapter (Fernet).

Never write plaintext bearer tokens to JSON configs, audit details, or LLM prompts.
Key: INTEGRATION_SECRET_KEY (url-safe base64 32 bytes) or derived from JWT secret.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
from typing import Any

from cryptography.fernet import Fernet, InvalidToken


def _fernet() -> Fernet:
    raw = (os.getenv("INTEGRATION_SECRET_KEY") or "").strip()
    if raw:
        key = raw.encode("utf-8") if len(raw) == 44 else base64.urlsafe_b64encode(
            hashlib.sha256(raw.encode("utf-8")).digest()
        )
    else:
        # Dev fallback — derive from JWT; production must set INTEGRATION_SECRET_KEY
        jwt = os.getenv("JWT_SECRET") or os.getenv("AIHUB_JWT_SECRET") or "change-me-in-production-please-use-long-secret"
        key = base64.urlsafe_b64encode(hashlib.sha256(f"integrations:{jwt}".encode()).digest())
    return Fernet(key)


def encrypt_token_blob(payload: dict[str, Any]) -> str:
    """Encrypt a dict that may contain access_token / refresh_token."""
    data = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    return _fernet().encrypt(data).decode("ascii")


def decrypt_token_blob(blob: str) -> dict[str, Any]:
    try:
        raw = _fernet().decrypt(blob.encode("ascii"))
    except InvalidToken as exc:
        raise ValueError("token_blob_invalid_or_wrong_key") from exc
    out = json.loads(raw.decode("utf-8"))
    if not isinstance(out, dict):
        raise ValueError("token_blob_not_object")
    return out


def public_token_meta(payload: dict[str, Any]) -> dict[str, Any]:
    """Safe fields for API/UI — never includes token values."""
    scopes = payload.get("scope") or payload.get("scopes") or ""
    if isinstance(scopes, str):
        scope_list = [s for s in scopes.replace(",", " ").split() if s]
    else:
        scope_list = list(scopes or [])
    return {
        "has_access_token": bool(payload.get("access_token")),
        "has_refresh_token": bool(payload.get("refresh_token")),
        "expires_at": payload.get("expires_at"),
        "scopes": scope_list,
        "account_id": payload.get("account_id") or payload.get("login"),
        "token_type": payload.get("token_type") or "bearer",
    }


SECRET_FIELD_NAMES = frozenset(
    {
        "access_token",
        "refresh_token",
        "token",
        "authorization",
        "client_secret",
        "webhook_secret",
    }
)


def redact_dict(d: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, v in (d or {}).items():
        if str(k).lower() in SECRET_FIELD_NAMES or "token" in str(k).lower() or "secret" in str(k).lower():
            out[k] = "***"
        elif isinstance(v, dict):
            out[k] = redact_dict(v)
        else:
            out[k] = v
    return out
