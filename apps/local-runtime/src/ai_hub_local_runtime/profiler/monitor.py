"""Dynamic Resource Snapshot stream — re-sample before tasks and on interval."""

from __future__ import annotations

import asyncio
import logging
import time
from collections import deque
from typing import AsyncIterator, Callable

from ai_hub_local_runtime.profiler.types import ResourceSnapshot

log = logging.getLogger("ai_hub_local_runtime.profiler.monitor")


class ResourceMonitor:
    """Keeps latest snapshot; emits when RAM/VRAM/pressure change meaningfully."""

    def __init__(
        self,
        take_snapshot: Callable[[], ResourceSnapshot],
        *,
        interval_sec: float = 5.0,
        history: int = 64,
        ram_delta_mb: int = 512,
        vram_delta_mb: int = 256,
    ) -> None:
        self._take = take_snapshot
        self.interval_sec = max(0.5, float(interval_sec))
        self.ram_delta_mb = ram_delta_mb
        self.vram_delta_mb = vram_delta_mb
        self._history: deque[ResourceSnapshot] = deque(maxlen=max(8, history))
        self._latest: ResourceSnapshot | None = None
        self._seq = 0
        self._task: asyncio.Task[None] | None = None
        self._subscribers: list[asyncio.Queue[ResourceSnapshot]] = []
        self._stopping = False

    @property
    def latest(self) -> ResourceSnapshot | None:
        return self._latest

    def refresh(self) -> ResourceSnapshot:
        """Force a new sample (call before assigning a new inference task)."""
        snap = self._take()
        self._seq += 1
        snap.sequence = self._seq
        prev = self._latest
        self._latest = snap
        self._history.append(snap)
        if prev is None or significant_change(
            prev, snap, ram_delta_mb=self.ram_delta_mb, vram_delta_mb=self.vram_delta_mb
        ):
            self._publish(snap)
        return snap

    def history(self) -> list[ResourceSnapshot]:
        return list(self._history)

    def _publish(self, snap: ResourceSnapshot) -> None:
        for q in list(self._subscribers):
            try:
                q.put_nowait(snap)
            except asyncio.QueueFull:
                try:
                    q.get_nowait()
                except asyncio.QueueEmpty:
                    pass
                try:
                    q.put_nowait(snap)
                except asyncio.QueueFull:
                    pass

    def subscribe(self, *, maxsize: int = 8) -> asyncio.Queue[ResourceSnapshot]:
        q: asyncio.Queue[ResourceSnapshot] = asyncio.Queue(maxsize=maxsize)
        self._subscribers.append(q)
        if self._latest is not None:
            try:
                q.put_nowait(self._latest)
            except asyncio.QueueFull:
                pass
        return q

    def unsubscribe(self, q: asyncio.Queue[ResourceSnapshot]) -> None:
        if q in self._subscribers:
            self._subscribers.remove(q)

    async def stream(self) -> AsyncIterator[ResourceSnapshot]:
        q = self.subscribe()
        try:
            while not self._stopping:
                snap = await q.get()
                yield snap
        finally:
            self.unsubscribe(q)

    async def start_background(self) -> None:
        if self._task is not None:
            return
        self._stopping = False
        self.refresh()

        async def _loop() -> None:
            while not self._stopping:
                try:
                    await asyncio.sleep(self.interval_sec)
                    self.refresh()
                except asyncio.CancelledError:
                    break
                except Exception:  # noqa: BLE001 — monitor must not kill Runtime
                    log.exception("resource_monitor_tick_failed")

        self._task = asyncio.create_task(_loop(), name="resource-monitor")

    async def stop(self) -> None:
        self._stopping = True
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None


def significant_change(
    prev: ResourceSnapshot,
    curr: ResourceSnapshot,
    *,
    ram_delta_mb: int = 512,
    vram_delta_mb: int = 256,
) -> bool:
    """True when scheduling should re-evaluate model fit."""
    if prev.memory.pressure != curr.memory.pressure:
        return True
    pa, ca = prev.memory.available_mb, curr.memory.available_mb
    if pa is None or ca is None:
        return pa != ca
    if abs(pa - ca) >= ram_delta_mb:
        return True
    # cgroup limit change (Docker shrink)
    if prev.memory.cgroup_limit_mb != curr.memory.cgroup_limit_mb:
        return True
    prev_v = _vram_free(prev)
    curr_v = _vram_free(curr)
    if prev_v is None and curr_v is None:
        return False
    if prev_v is None or curr_v is None:
        return True
    return abs(prev_v - curr_v) >= vram_delta_mb


def _vram_free(snap: ResourceSnapshot) -> int | None:
    if not snap.gpus:
        return None
    g = snap.gpus[0]
    if g.unified_memory:
        return snap.memory.available_mb
    return g.vram_free_mb


def age_sec(snap: ResourceSnapshot, *, now: float | None = None) -> float:
    return (now if now is not None else time.time()) - snap.at
