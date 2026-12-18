"""Model Residency Manager — leases, idle TTL, eviction, hysteresis, pressure."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from typing import Any

from ai_hub_local_runtime.adapters.base import InferenceAdapter

log = logging.getLogger("ai_hub_local_runtime.residency")


@dataclass
class ResidentModel:
    model_id: str
    loaded_at: float
    last_used: float
    leases: int = 0
    generating: int = 0
    pinned: bool = False
    ram_mb: int = 0


@dataclass
class ResidencyConfig:
    max_loaded: int = 2
    idle_timeout_sec: float = 300.0
    hysteresis_sec: float = 15.0  # min time between eviction of same slot churn
    pressure_evict_idle_sec: float = 30.0


class ResidencyManager:
    def __init__(
        self,
        adapter: InferenceAdapter,
        *,
        max_loaded: int = 2,
        idle_timeout_sec: float = 300.0,
    ) -> None:
        self.adapter = adapter
        self.cfg = ResidencyConfig(max_loaded=max(1, max_loaded), idle_timeout_sec=idle_timeout_sec)
        self._models: dict[str, ResidentModel] = {}
        self._order: list[str] = []  # LRU: oldest at front
        self._faulty: set[str] = set()
        self._last_evict_at: float = 0.0
        self._pressure: str = "normal"

    def snapshot(self) -> dict[str, Any]:
        return {
            "loaded": list(self._order),
            "faulty": sorted(self._faulty),
            "max_loaded": self.cfg.max_loaded,
            "pressure": self._pressure,
            "residents": {
                mid: {
                    "leases": m.leases,
                    "generating": m.generating,
                    "pinned": m.pinned,
                    "ram_mb": m.ram_mb,
                    "idle_sec": round(time.time() - m.last_used, 3),
                }
                for mid, m in self._models.items()
            },
        }

    def set_pressure(self, level: str) -> None:
        self._pressure = level if level in {"normal", "warn", "critical"} else "unknown"

    def acquire_lease(self, model_id: str) -> None:
        m = self._models.get(model_id)
        if m:
            m.leases += 1
            m.last_used = time.time()

    def release_lease(self, model_id: str) -> None:
        m = self._models.get(model_id)
        if m and m.leases > 0:
            m.leases -= 1
            m.last_used = time.time()

    def begin_generation(self, model_id: str) -> None:
        m = self._models.get(model_id)
        if m:
            m.generating += 1
            m.last_used = time.time()

    def end_generation(self, model_id: str) -> None:
        m = self._models.get(model_id)
        if m and m.generating > 0:
            m.generating -= 1
            m.last_used = time.time()

    def is_generating(self, model_id: str) -> bool:
        m = self._models.get(model_id)
        return bool(m and m.generating > 0)

    async def ensure_loaded(self, model_ref: str, *, ram_mb: int = 0) -> None:
        if model_ref in self._faulty:
            raise RuntimeError(f"model_marked_faulty:{model_ref}")
        if model_ref in self._models:
            self._touch(model_ref)
            return
        await self._make_room(for_model=model_ref)
        try:
            await self.adapter.load_model(model_ref)
            now = time.time()
            self._models[model_ref] = ResidentModel(
                model_id=model_ref, loaded_at=now, last_used=now, ram_mb=ram_mb
            )
            self._order.append(model_ref)
        except Exception as exc:
            self._faulty.add(model_ref)
            log.error("load_failed model=%s err=%s", model_ref, exc)
            raise

    async def unload(self, model_ref: str, *, force: bool = False) -> bool:
        m = self._models.get(model_ref)
        if not m:
            return False
        if m.generating > 0 and not force:
            raise RuntimeError("cannot_unload_during_generation")
        if m.leases > 0 and not force:
            raise RuntimeError("cannot_unload_with_active_leases")
        if m.pinned and not force:
            raise RuntimeError("cannot_unload_pinned")
        try:
            await self.adapter.unload_model(model_ref)
        except Exception as exc:  # noqa: BLE001
            log.warning("unload_failed model=%s err=%s", model_ref, exc)
        self._models.pop(model_ref, None)
        if model_ref in self._order:
            self._order.remove(model_ref)
        self._last_evict_at = time.time()
        return True

    async def tick(self) -> list[str]:
        """Idle eviction + pressure-driven controlled degradation."""
        evicted: list[str] = []
        now = time.time()
        idle_limit = self.cfg.idle_timeout_sec
        if self._pressure == "warn":
            idle_limit = min(idle_limit, 60.0)
        elif self._pressure == "critical":
            idle_limit = min(idle_limit, self.cfg.pressure_evict_idle_sec)

        for mid in list(self._order):
            m = self._models.get(mid)
            if not m:
                continue
            if m.generating > 0 or m.leases > 0 or m.pinned:
                continue
            if now - m.last_used >= idle_limit:
                # Hysteresis: avoid rapid churn
                if now - self._last_evict_at < self.cfg.hysteresis_sec and self._pressure == "normal":
                    continue
                if await self.unload(mid):
                    evicted.append(mid)
        if self._pressure == "critical":
            # Cancel-friendly: unload any idle remaining even with leases==0
            for mid in list(self._order):
                m = self._models.get(mid)
                if m and m.generating == 0 and m.leases == 0 and not m.pinned:
                    if await self.unload(mid):
                        evicted.append(mid)
        return evicted

    async def recover_after_runtime_fault(self) -> None:
        """Drop residency bookkeeping after engine crash — Runtime process stays up."""
        self._models.clear()
        self._order.clear()
        log.warning("residency_cleared_after_runtime_fault")

    def mark_faulty(self, model_ref: str, reason: str = "") -> None:
        self._faulty.add(model_ref)
        self._models.pop(model_ref, None)
        if model_ref in self._order:
            self._order.remove(model_ref)
        log.warning("model_faulty model=%s reason=%s", model_ref, reason)

    def clear_fault(self, model_ref: str) -> None:
        self._faulty.discard(model_ref)

    def _touch(self, model_ref: str) -> None:
        m = self._models[model_ref]
        m.last_used = time.time()
        if model_ref in self._order:
            self._order.remove(model_ref)
            self._order.append(model_ref)

    async def _make_room(self, *, for_model: str) -> None:
        while len(self._order) >= self.cfg.max_loaded:
            victim = self._pick_eviction_victim(exclude=for_model)
            if victim is None:
                raise RuntimeError("no_evictable_resident_slot")
            # Hysteresis against thrashing
            if time.time() - self._last_evict_at < self.cfg.hysteresis_sec and self._pressure == "normal":
                # Still must free a slot for new load — allow one eviction
                pass
            await self.unload(victim, force=False)

    def _pick_eviction_victim(self, *, exclude: str) -> str | None:
        # Prefer idle, not generating, no leases — LRU order
        for mid in list(self._order):
            if mid == exclude:
                continue
            m = self._models.get(mid)
            if not m:
                continue
            if m.generating > 0 or m.leases > 0 or m.pinned:
                continue
            return mid
        return None
