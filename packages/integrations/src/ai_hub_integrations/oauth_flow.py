"""OAuth authorize/callback state (CSRF) — codes exchanged by connectors."""

from __future__ import annotations

import hashlib
import hmac
import os
import secrets
import time
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlencode


@dataclass
class OAuthState:
    provider: str
    hub_id: str
    user_id: str
    project_id: str | None
    redirect_uri: str
    scopes: list[str]
    code_verifier: str | None
    created_at: float


_STATE: dict[str, OAuthState] = {}


def _sign(payload: str) -> str:
    key = (os.getenv("INTEGRATION_SECRET_KEY") or os.getenv("JWT_SECRET") or "dev").encode()
    return hmac.new(key, payload.encode(), hashlib.sha256).hexdigest()[:24]


def begin_oauth(
    *,
    provider: str,
    hub_id: str,
    user_id: str,
    redirect_uri: str,
    scopes: list[str],
    project_id: str | None = None,
    use_pkce: bool = True,
) -> tuple[str, str | None]:
    """Return (state, code_verifier)."""
    nonce = secrets.token_urlsafe(24)
    state = f"{provider}.{nonce}.{_sign(nonce)}"
    verifier = secrets.token_urlsafe(48) if use_pkce else None
    _STATE[state] = OAuthState(
        provider=provider,
        hub_id=hub_id,
        user_id=user_id,
        project_id=project_id,
        redirect_uri=redirect_uri,
        scopes=list(scopes),
        code_verifier=verifier,
        created_at=time.time(),
    )
    return state, verifier


def pop_oauth_state(state: str, *, max_age_sec: float = 600) -> OAuthState | None:
    item = _STATE.pop(state, None)
    if not item:
        return None
    if time.time() - item.created_at > max_age_sec:
        return None
    return item


def build_authorize_url(
    authorize_base: str,
    *,
    client_id: str,
    redirect_uri: str,
    state: str,
    scopes: list[str],
    code_challenge: str | None = None,
    extra: dict[str, Any] | None = None,
) -> str:
    q: dict[str, str] = {
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "state": state,
        "response_type": "code",
        "scope": " ".join(scopes),
    }
    if code_challenge:
        q["code_challenge"] = code_challenge
        q["code_challenge_method"] = "S256"
    if extra:
        q.update({k: str(v) for k, v in extra.items()})
    sep = "&" if "?" in authorize_base else "?"
    return f"{authorize_base}{sep}{urlencode(q)}"


def pkce_challenge(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    import base64

    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
