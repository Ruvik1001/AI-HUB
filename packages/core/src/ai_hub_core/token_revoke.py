"""Refresh-token revocation (jti denylist) via Redis with optional memory for tests."""

from __future__ import annotations

import threading
import time

from ai_hub_core.redis_store import get_redis, redis_has_flag, redis_set_flag

_LOCK = threading.Lock()
_MEMORY: dict[str, float] = {}


def _key(jti: str) -> str:
    return f"aihub:revoke:{jti}"


def revoke_jti(jti: str, *, ttl_sec: int = 14 * 24 * 3600) -> None:
    jti = str(jti)
    redis_set_flag(_key(jti), ttl_sec=ttl_sec)
    with _LOCK:
        _MEMORY[jti] = time.time() + ttl_sec


def is_revoked(jti: str) -> bool:
    jti = str(jti)
    flag = redis_has_flag(_key(jti))
    if flag is True:
        return True
    with _LOCK:
        exp = _MEMORY.get(jti)
        if exp is None:
            return False
        if time.time() > exp:
            _MEMORY.pop(jti, None)
            return False
        return True


def revoke_requires_redis() -> bool:
    """Production should prefer Redis; tests may use memory."""
    return get_redis() is not None
