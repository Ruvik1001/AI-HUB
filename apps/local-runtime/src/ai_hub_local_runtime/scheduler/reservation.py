"""Centralized resource reservation — no sum over budget; leases + fairness."""

from __future__ import annotations

import threading
import time
import uuid
from collections import deque
from dataclasses import dataclass, field
from typing import Any

from ai_hub_local_runtime.scheduler.types import PRIORITY_WEIGHT, Reservation, TaskPriority


class ReservationError(RuntimeError):
    pass


@dataclass
class Waiter:
    lease_id: str
    ram_mb: int
    vram_mb: int
    priority: str
    enqueued_at: float
    event: threading.Event = field(default_factory=threading.Event)
    result: Reservation | None = None
    error: str | None = None


class ResourceReservations:
    """Bounded pool of RAM/VRAM with priority wait queue and lease expiry."""

    def __init__(
        self,
        *,
        max_queue: int = 32,
        default_lease_sec: float = 120.0,
    ) -> None:
        self.max_queue = max(1, max_queue)
        self.default_lease_sec = default_lease_sec
        self._lock = threading.Lock()
        self._budget_ram = 0
        self._budget_vram = 0
        self._used_ram = 0
        self._used_vram = 0
        self._leases: dict[str, Reservation] = {}
        self._waiters: deque[Waiter] = deque()

    def set_budget(self, *, ram_mb: int, vram_mb: int = 0) -> None:
        with self._lock:
            self._budget_ram = max(0, int(ram_mb))
            self._budget_vram = max(0, int(vram_mb))
            self._expire_locked(time.time())
            self._drain_waiters_locked()

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            self._expire_locked(time.time())
            return {
                "budget_ram_mb": self._budget_ram,
                "budget_vram_mb": self._budget_vram,
                "used_ram_mb": self._used_ram,
                "used_vram_mb": self._used_vram,
                "leases": [r.to_dict() for r in self._leases.values()],
                "queue_depth": len(self._waiters),
            }

    def try_acquire(
        self,
        *,
        model_id: str,
        ram_mb: int,
        vram_mb: int = 0,
        priority: str = TaskPriority.NORMAL.value,
        lease_sec: float | None = None,
    ) -> Reservation | None:
        with self._lock:
            self._expire_locked(time.time())
            if self._can_fit_locked(ram_mb, vram_mb):
                return self._grant_locked(model_id, ram_mb, vram_mb, priority, lease_sec)
            return None

    def acquire(
        self,
        *,
        model_id: str,
        ram_mb: int,
        vram_mb: int = 0,
        priority: str = TaskPriority.NORMAL.value,
        lease_sec: float | None = None,
        timeout_sec: float = 30.0,
    ) -> Reservation:
        got = self.try_acquire(
            model_id=model_id, ram_mb=ram_mb, vram_mb=vram_mb, priority=priority, lease_sec=lease_sec
        )
        if got:
            return got
        waiter = Waiter(
            lease_id=str(uuid.uuid4()),
            ram_mb=ram_mb,
            vram_mb=vram_mb,
            priority=priority,
            enqueued_at=time.time(),
        )
        with self._lock:
            if len(self._waiters) >= self.max_queue:
                raise ReservationError("backpressure_queue_full")
            self._waiters.append(waiter)
            self._waiters = deque(sorted(self._waiters, key=self._waiter_key))
        if not waiter.event.wait(timeout=timeout_sec):
            with self._lock:
                try:
                    self._waiters.remove(waiter)
                except ValueError:
                    pass
            raise ReservationError("reservation_timeout")
        if waiter.error:
            raise ReservationError(waiter.error)
        if waiter.result is None:
            raise ReservationError("reservation_failed")
        # Attach model_id after grant of anonymous waiter
        waiter.result.model_id = model_id
        return waiter.result

    def release(self, lease_id: str) -> None:
        with self._lock:
            res = self._leases.pop(lease_id, None)
            if not res:
                return
            self._used_ram = max(0, self._used_ram - res.ram_mb)
            self._used_vram = max(0, self._used_vram - res.vram_mb)
            self._drain_waiters_locked()

    def mark_generation(self, lease_id: str, active: bool) -> None:
        with self._lock:
            res = self._leases.get(lease_id)
            if res:
                res.generation_active = active
                if active:
                    # Extend lease while generating
                    res.expires_at = max(res.expires_at, time.time() + self.default_lease_sec)

    def _can_fit_locked(self, ram_mb: int, vram_mb: int) -> bool:
        return (self._used_ram + ram_mb <= self._budget_ram) and (
            self._used_vram + vram_mb <= self._budget_vram
        )

    def _grant_locked(
        self,
        model_id: str,
        ram_mb: int,
        vram_mb: int,
        priority: str,
        lease_sec: float | None,
    ) -> Reservation:
        now = time.time()
        ttl = lease_sec if lease_sec is not None else self.default_lease_sec
        res = Reservation(
            lease_id=str(uuid.uuid4()),
            model_id=model_id,
            ram_mb=int(ram_mb),
            vram_mb=int(vram_mb),
            priority=priority,
            acquired_at=now,
            expires_at=now + max(5.0, ttl),
        )
        self._leases[res.lease_id] = res
        self._used_ram += res.ram_mb
        self._used_vram += res.vram_mb
        return res

    def _expire_locked(self, now: float) -> None:
        expired = [
            lid
            for lid, r in self._leases.items()
            if (not r.generation_active) and r.expires_at <= now
        ]
        for lid in expired:
            r = self._leases.pop(lid)
            self._used_ram = max(0, self._used_ram - r.ram_mb)
            self._used_vram = max(0, self._used_vram - r.vram_mb)

    def _drain_waiters_locked(self) -> None:
        remaining: deque[Waiter] = deque()
        for w in sorted(self._waiters, key=self._waiter_key):
            if self._can_fit_locked(w.ram_mb, w.vram_mb):
                w.result = self._grant_locked("pending", w.ram_mb, w.vram_mb, w.priority, None)
                w.event.set()
            else:
                remaining.append(w)
        self._waiters = remaining

    @staticmethod
    def _waiter_key(w: Waiter) -> tuple:
        # Higher priority first, then earlier enqueue (fairness)
        return (-PRIORITY_WEIGHT.get(w.priority, 5), w.enqueued_at)
