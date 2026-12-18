"""Budget reservation to prevent concurrent overspend races."""

from __future__ import annotations

import threading
import time
import uuid
from dataclasses import dataclass, field


@dataclass
class Reservation:
    id: str
    hub_id: str
    user_id: str
    project_id: str | None
    amount_usd: float
    created_at: float = field(default_factory=time.time)
    expires_at: float = 0.0


_LOCK = threading.Lock()
_ACTIVE: dict[str, Reservation] = {}
DEFAULT_TTL_SEC = 180.0


def _purge_locked(now: float | None = None) -> None:
    t = now if now is not None else time.time()
    dead = [k for k, r in _ACTIVE.items() if r.expires_at and r.expires_at < t]
    for k in dead:
        _ACTIVE.pop(k, None)


def reserved_total(
    *,
    hub_id: str,
    user_id: str | None = None,
    project_id: str | None = None,
) -> float:
    with _LOCK:
        _purge_locked()
        total = 0.0
        for r in _ACTIVE.values():
            if r.hub_id != hub_id:
                continue
            if user_id is not None and r.user_id != user_id:
                continue
            if project_id is not None and r.project_id != project_id:
                continue
            total += r.amount_usd
        return total


def reserve(
    *,
    hub_id: str,
    user_id: str,
    amount_usd: float,
    project_id: str | None = None,
    ttl_sec: float = DEFAULT_TTL_SEC,
) -> Reservation:
    if amount_usd < 0:
        raise ValueError("negative_reservation")
    rid = str(uuid.uuid4())
    now = time.time()
    res = Reservation(
        id=rid,
        hub_id=hub_id,
        user_id=str(user_id),
        project_id=str(project_id) if project_id else None,
        amount_usd=float(amount_usd),
        created_at=now,
        expires_at=now + float(ttl_sec),
    )
    with _LOCK:
        _purge_locked(now)
        _ACTIVE[rid] = res
    return res


def release(reservation_id: str) -> bool:
    with _LOCK:
        return _ACTIVE.pop(reservation_id, None) is not None


def commit(reservation_id: str) -> bool:
    """Drop reservation after usage is recorded (reconciliation)."""
    return release(reservation_id)


def active_count(*, hub_id: str, user_id: str | None = None) -> int:
    with _LOCK:
        _purge_locked()
        n = 0
        for r in _ACTIVE.values():
            if r.hub_id != hub_id:
                continue
            if user_id is not None and r.user_id != user_id:
                continue
            n += 1
        return n
