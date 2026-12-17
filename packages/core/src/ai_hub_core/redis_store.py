"""Sync Redis helper with reconnect/backoff (no permanent failed-cache)."""

from __future__ import annotations

import json
import logging
import os
import time
from typing import Any

logger = logging.getLogger(__name__)

_client = None
_next_probe_at = 0.0
_backoff_sec = 0.5
_MAX_BACKOFF = 30.0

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


def reset_redis_client() -> None:
    global _client, _next_probe_at, _backoff_sec
    _client = None
    _next_probe_at = 0.0
    _backoff_sec = 0.5


def get_redis():
    """Return sync Redis client, or None if unavailable (will retry after backoff)."""
    global _client, _next_probe_at, _backoff_sec
    now = time.time()
    if _client is not None:
        try:
            _client.ping()
            _backoff_sec = 0.5
            return _client
        except Exception:  # noqa: BLE001
            logger.debug("redis ping failed; will reconnect")
            _client = None
            _next_probe_at = now + _backoff_sec
            _backoff_sec = min(_MAX_BACKOFF, _backoff_sec * 2)
            return None

    if now < _next_probe_at:
        return None

    try:
        import redis
    except ImportError:
        _next_probe_at = now + _MAX_BACKOFF
        return None
    try:
        client = redis.Redis.from_url(
            _redis_url(), decode_responses=True, socket_connect_timeout=0.5
        )
        client.ping()
        _client = client
        _backoff_sec = 0.5
        _next_probe_at = 0.0
        return _client
    except Exception as exc:  # noqa: BLE001
        logger.debug("redis unavailable: %s", exc)
        _client = None
        _next_probe_at = now + _backoff_sec
        _backoff_sec = min(_MAX_BACKOFF, _backoff_sec * 2)
        return None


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
    try:
        if ttl_sec is not None:
            r.setex(key, ttl_sec, payload)
        else:
            r.set(key, payload)
        return True
    except Exception:  # noqa: BLE001
        reset_redis_client()
        return False


def redis_getdel_json(key: str) -> dict[str, Any] | None:
    r = get_redis()
    if not r:
        return None
    try:
        raw = r.eval(_GETDEL_LUA, 1, key)
    except Exception as exc:  # noqa: BLE001
        logger.debug("redis getdel failed: %s", exc)
        reset_redis_client()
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
    try:
        r.delete(key)
        return True
    except Exception:  # noqa: BLE001
        reset_redis_client()
        return False


def redis_set_flag(key: str, *, ttl_sec: int = 3600) -> bool:
    r = get_redis()
    if not r:
        return False
    try:
        r.setex(key, ttl_sec, "1")
        return True
    except Exception:  # noqa: BLE001
        reset_redis_client()
        return False


def redis_has_flag(key: str) -> bool | None:
    r = get_redis()
    if not r:
        return None
    try:
        return bool(r.exists(key))
    except Exception:  # noqa: BLE001
        reset_redis_client()
        return None
