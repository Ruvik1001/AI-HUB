"""Resource isolation — concurrency, timeouts, input bounds, pressure actions."""

from __future__ import annotations

import asyncio
import threading
import time
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any, AsyncIterator


class IsolationError(RuntimeError):
    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(code if not detail else f"{code}:{detail}")
        self.code = code
        self.detail = detail


@dataclass
class IsolationLimits:
    max_concurrent_inferences: int = 2
    max_queue_depth: int = 16
    max_messages: int = 64
    max_message_chars: int = 100_000
    max_total_input_chars: int = 400_000
    max_context_tokens: int = 32_768
    inference_timeout_sec: float = 120.0
    max_ram_fraction: float = 0.85  # soft policy signal for scheduler/budget
    max_vram_fraction: float = 0.90


class RequestGate:
    """Bounded concurrent inference + wait queue."""

    def __init__(self, limits: IsolationLimits | None = None) -> None:
        self.limits = limits or IsolationLimits()
        self._sem = asyncio.Semaphore(max(1, self.limits.max_concurrent_inferences))
        self._lock = threading.Lock()
        self._waiting = 0
        self._active = 0
        self._rejected = 0

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return {
                "active": self._active,
                "waiting": self._waiting,
                "rejected": self._rejected,
                "max_concurrent": self.limits.max_concurrent_inferences,
                "max_queue": self.limits.max_queue_depth,
            }

    @asynccontextmanager
    async def acquire(self) -> AsyncIterator[None]:
        with self._lock:
            # Bound waiters even when slots free shortly — prevents unbounded pile-up
            if self._waiting >= self.limits.max_queue_depth:
                self._rejected += 1
                raise IsolationError("queue_full")
            self._waiting += 1
        try:
            await self._sem.acquire()
        except Exception:
            with self._lock:
                self._waiting = max(0, self._waiting - 1)
            raise
        with self._lock:
            self._waiting = max(0, self._waiting - 1)
            self._active += 1
        try:
            yield
        finally:
            with self._lock:
                self._active = max(0, self._active - 1)
            self._sem.release()


def validate_chat_input(
    messages: list[dict[str, Any]],
    *,
    context_tokens: int,
    limits: IsolationLimits,
) -> None:
    if len(messages) > limits.max_messages:
        raise IsolationError("too_many_messages", str(len(messages)))
    if context_tokens > limits.max_context_tokens:
        raise IsolationError("context_too_large", str(context_tokens))
    total = 0
    for m in messages:
        content = m.get("content") if isinstance(m, dict) else ""
        text = content if isinstance(content, str) else str(content or "")
        if len(text) > limits.max_message_chars:
            raise IsolationError("message_too_large")
        total += len(text)
    if total > limits.max_total_input_chars:
        raise IsolationError("input_too_large", str(total))


async def run_with_timeout(coro, timeout_sec: float):
    try:
        return await asyncio.wait_for(coro, timeout=timeout_sec)
    except asyncio.TimeoutError as exc:
        raise IsolationError("inference_timeout", str(timeout_sec)) from exc


class PressureController:
    """On critical memory pressure: request residency eviction (caller supplies hook)."""

    def __init__(self) -> None:
        self._last_action_at = 0.0
        self._actions = 0

    async def on_pressure(
        self,
        level: str,
        *,
        evict_idle,
        min_interval_sec: float = 5.0,
    ) -> list[str]:
        if level != "critical":
            return []
        now = time.time()
        if now - self._last_action_at < min_interval_sec:
            return []
        self._last_action_at = now
        self._actions += 1
        evicted = await evict_idle()
        return list(evicted or [])

    def snapshot(self) -> dict[str, Any]:
        return {"pressure_actions": self._actions, "last_action_at": self._last_action_at}
