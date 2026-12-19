"""Telegram link codes — Redis-backed when available, memory fallback for single-node tests.

Multi-replica API requires Redis (or equivalent) so mint on replica A can be consumed on B.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from ai_hub_core.redis_store import redis_delete, redis_get_json, redis_getdel_json, redis_set_json

from ai_hub_api.state import LINK_CODE_TTL_MINUTES, LINK_CODES, LinkCodeEntry

_KEY_PREFIX = "aihub:link_code:"


def _key(code: str) -> str:
    return f"{_KEY_PREFIX}{code}"


def purge_expired_link_codes() -> None:
    now = datetime.now(UTC)
    dead = [c for c, e in LINK_CODES.items() if e.expires_at <= now]
    for c in dead:
        LINK_CODES.pop(c, None)
        redis_delete(_key(c))


def mint_link_code(user_id: uuid.UUID) -> tuple[str, str, datetime]:
    purge_expired_link_codes()
    code = uuid.uuid4().hex[:8]
    expires_at = datetime.now(UTC) + timedelta(minutes=LINK_CODE_TTL_MINUTES)
    entry = LinkCodeEntry(user_id=user_id, expires_at=expires_at)
    LINK_CODES[code] = entry
    redis_set_json(
        _key(code),
        {"user_id": str(user_id), "expires_at": expires_at.isoformat()},
        ttl_sec=LINK_CODE_TTL_MINUTES * 60,
    )
    return code, f"{LINK_CODE_TTL_MINUTES}m", expires_at


def consume_link_code(code: str | None) -> uuid.UUID | None:
    if not code:
        return None
    purge_expired_link_codes()
    raw = str(code).strip()
    # Prefer atomic Redis getdel so two replicas cannot both redeem.
    payload = redis_getdel_json(_key(raw))
    if payload and isinstance(payload, dict):
        LINK_CODES.pop(raw, None)
        try:
            exp = datetime.fromisoformat(str(payload.get("expires_at")))
            if exp.tzinfo is None:
                exp = exp.replace(tzinfo=UTC)
            if exp <= datetime.now(UTC):
                return None
            return uuid.UUID(str(payload["user_id"]))
        except Exception:  # noqa: BLE001
            return None
    # Fallback: process-local (tests / Redis down)
    entry = LINK_CODES.pop(raw, None)
    if not entry:
        # Last chance: non-destructive read if getdel unavailable on older Redis
        stale = redis_get_json(_key(raw))
        if stale and isinstance(stale, dict):
            redis_delete(_key(raw))
            try:
                return uuid.UUID(str(stale["user_id"]))
            except Exception:  # noqa: BLE001
                return None
        return None
    if entry.expires_at <= datetime.now(UTC):
        return None
    return entry.user_id
