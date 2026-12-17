"""Sync Redis helper for durable process state (approvals, lockdown, abort flags)."""

from __future__ import annotations

import json
import logging
import os
from typing import Any

logger = logging.getLogger(__name__)

_client = None
_client_failed = False

# Atomic get-and-delete for one-shot tokens
_GETDEL_LUA = """
local v = redis.call('GET', KEYS[1])
if v == false then
  return false
end
redis.call('DEL', KEYS[1])
return v
"""


def _redis_url() -> str:
    return os.getenv("REDIS_URL", "redis://localhost:6379/0")


def get_redis():
    """Return a sync Redis client, or None if unavailable."""
    global _client, _client_failed
    if _client_failed:
        return None
    if _client is not None:
        return _client
    try:
        import redis
    except ImportError:
        _client_failed = True
        return None
    try:
        client = redis.Redis.from_url(
            _redis_url(), decode_responses=True, socket_connect_timeout=0.5
        )
        client.ping()
        _client = client
        return _client
    except Exception as exc:  # noqa: BLE001 — soft fallback probe
        logger.debug("redis unavailable: %s", exc)
        _client_failed = True
        return None


def reset_redis_client() -> None:
    """Test helper: clear cached client so next call re-probes."""
    global _client, _client_failed
    _client = None
    _client_failed = False


def redis_get_json(key: str) -> dict[str, Any] | None:
    r = get_redis()
    if not r:
        return None
    raw = r.get(key)
    if not raw:
        return None
    try:
        data = json.loads(raw)
        return data if isinstance(data, dict) else None
    except json.JSONDecodeError:
        return None


def redis_set_json(key: str, value: dict[str, Any], *, ttl_sec: int | None = None) -> bool:
    r = get_redis()
    if not r:
        return False
    payload = json.dumps(value, default=str)
    if ttl_sec is not None:
        r.setex(key, ttl_sec, payload)
    else:
        r.set(key, payload)
    return True


def redis_getdel_json(key: str) -> dict[str, Any] | None:
    """Atomically get and delete a JSON value (one-shot consumption)."""
    r = get_redis()
    if not r:
        return None
    try:
        raw = r.eval(_GETDEL_LUA, 1, key)
    except Exception as exc:  # noqa: BLE001
        logger.debug("redis getdel failed: %s", exc)
        return None
    if not raw:
        return None
    try:
        data = json.loads(raw)
        return data if isinstance(data, dict) else None
    except json.JSONDecodeError:
        return None


def redis_delete(key: str) -> bool:
    r = get_redis()
    if not r:
        return False
    r.delete(key)
    return True


def redis_set_flag(key: str, *, ttl_sec: int = 3600) -> bool:
    r = get_redis()
    if not r:
        return False
    r.setex(key, ttl_sec, "1")
    return True


def redis_has_flag(key: str) -> bool | None:
    """True/False if Redis reachable; None if Redis unavailable."""
    r = get_redis()
    if not r:
        return None
    return bool(r.exists(key))
