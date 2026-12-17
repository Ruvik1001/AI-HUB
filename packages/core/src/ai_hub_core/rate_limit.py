"""Simple sliding-window rate limit (Redis preferred, process memory fallback)."""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque

from ai_hub_core.redis_store import get_redis

_LOCK = threading.Lock()
_HITS: dict[str, deque[float]] = defaultdict(deque)


def check_rate_limit(key: str, *, limit: int, window_sec: int) -> tuple[bool, int]:
    """Return (allowed, remaining)."""
    now = time.time()
    r = get_redis()
    if r is not None:
        rk = f"aihub:rl:{key}"
        pipe = r.pipeline()
        pipe.zremrangebyscore(rk, 0, now - window_sec)
        pipe.zadd(rk, {str(now): now})
        pipe.zcard(rk)
        pipe.expire(rk, window_sec + 1)
        _, _, count, _ = pipe.execute()
        allowed = int(count) <= limit
        remaining = max(0, limit - int(count))
        return allowed, remaining

    with _LOCK:
        q = _HITS[key]
        while q and q[0] < now - window_sec:
            q.popleft()
        if len(q) >= limit:
            return False, 0
        q.append(now)
        return True, limit - len(q)
