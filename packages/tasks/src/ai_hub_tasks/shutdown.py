"""Graceful worker shutdown: stop intake, drain, checkpoint, release or wait lease."""

from __future__ import annotations

import asyncio
import threading
from dataclasses import dataclass, field


@dataclass
class ShutdownController:
    """Process-local flag; lease expiry remains the safety net if drain times out."""

    stopping: bool = False
    intake_closed: bool = False
    active: set[str] = field(default_factory=set)
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def begin_shutdown(self) -> None:
        with self._lock:
            self.stopping = True
            self.intake_closed = True

    def accept_intake(self) -> bool:
        with self._lock:
            return not self.intake_closed

    def track(self, task_id: str) -> None:
        with self._lock:
            self.active.add(task_id)

    def untrack(self, task_id: str) -> None:
        with self._lock:
            self.active.discard(task_id)

    async def drain(self, *, timeout_sec: float = 30.0) -> dict:
        self.begin_shutdown()
        deadline = asyncio.get_event_loop().time() + timeout_sec
        while True:
            with self._lock:
                remaining = list(self.active)
            if not remaining:
                return {"ok": True, "drained": True, "remaining": []}
            if asyncio.get_event_loop().time() >= deadline:
                return {
                    "ok": True,
                    "drained": False,
                    "remaining": remaining,
                    "note": "wait_for_lease_expiry",
                }
            await asyncio.sleep(0.2)


SHUTDOWN = ShutdownController()
