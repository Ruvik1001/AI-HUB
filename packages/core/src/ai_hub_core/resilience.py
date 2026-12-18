"""Process-local resilience primitives: circuit breaker, budgets, deadlines.

These are libraries used by API/workers — not a separate microservice.
State is per-process; for multi-instance deployments pair with Redis when needed.
"""

from __future__ import annotations

import random
import time
from dataclasses import dataclass, field
from enum import Enum
from threading import Lock
from typing import Any, Callable, TypeVar

T = TypeVar("T")


class CircuitState(str, Enum):
    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


@dataclass
class CircuitBreaker:
    """Simple failure-threshold breaker with half-open probe."""

    name: str
    failure_threshold: int = 5
    recovery_timeout_sec: float = 30.0
    half_open_successes: int = 1
    _failures: int = 0
    _state: CircuitState = CircuitState.CLOSED
    _opened_at: float = 0.0
    _half_open_ok: int = 0
    _lock: Lock = field(default_factory=Lock)

    def allow(self) -> bool:
        with self._lock:
            if self._state == CircuitState.CLOSED:
                return True
            if self._state == CircuitState.OPEN:
                if time.monotonic() - self._opened_at >= self.recovery_timeout_sec:
                    self._state = CircuitState.HALF_OPEN
                    self._half_open_ok = 0
                    return True
                return False
            return True  # half-open: allow probe

    def record_success(self) -> None:
        with self._lock:
            if self._state == CircuitState.HALF_OPEN:
                self._half_open_ok += 1
                if self._half_open_ok >= self.half_open_successes:
                    self._state = CircuitState.CLOSED
                    self._failures = 0
            else:
                self._failures = 0
                self._state = CircuitState.CLOSED

    def record_failure(self) -> None:
        with self._lock:
            self._failures += 1
            if self._state == CircuitState.HALF_OPEN or self._failures >= self.failure_threshold:
                self._state = CircuitState.OPEN
                self._opened_at = time.monotonic()

    @property
    def state(self) -> CircuitState:
        with self._lock:
            return self._state

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return {
                "name": self.name,
                "state": self._state.value,
                "failures": self._failures,
            }


_BREAKERS: dict[str, CircuitBreaker] = {}
_BREAKERS_LOCK = Lock()


def get_breaker(name: str, **kwargs: Any) -> CircuitBreaker:
    with _BREAKERS_LOCK:
        if name not in _BREAKERS:
            _BREAKERS[name] = CircuitBreaker(name=name, **kwargs)
        return _BREAKERS[name]


def reset_breakers_for_tests() -> None:
    with _BREAKERS_LOCK:
        _BREAKERS.clear()


def backoff_with_jitter(
    attempt: int,
    *,
    base_sec: float = 1.0,
    max_sec: float = 60.0,
    jitter_ratio: float = 0.2,
) -> float:
    """Exponential backoff with full jitter (AWS-style)."""
    exp = min(max_sec, base_sec * (2 ** max(0, attempt - 1)))
    j = exp * jitter_ratio
    return max(0.0, exp - j + random.random() * (2 * j))


def call_with_breaker(
    breaker: CircuitBreaker,
    fn: Callable[[], T],
    *,
    open_error: type[Exception] = RuntimeError,
) -> T:
    if not breaker.allow():
        raise open_error(f"circuit_open:{breaker.name}")
    try:
        out = fn()
        breaker.record_success()
        return out
    except Exception:
        breaker.record_failure()
        raise
