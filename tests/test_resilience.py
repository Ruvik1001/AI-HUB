"""Unit: circuit breaker + backoff jitter."""

from __future__ import annotations

import pytest

pytestmark = pytest.mark.unit

from ai_hub_core.resilience import (
    CircuitBreaker,
    CircuitState,
    backoff_with_jitter,
    call_with_breaker,
    reset_breakers_for_tests,
)


def setup_function() -> None:
    reset_breakers_for_tests()


def test_breaker_opens_after_threshold():
    b = CircuitBreaker(name="t", failure_threshold=3, recovery_timeout_sec=60)
    for _ in range(3):
        b.record_failure()
    assert b.state == CircuitState.OPEN
    assert b.allow() is False


def test_breaker_half_open_then_close():
    b = CircuitBreaker(name="t2", failure_threshold=1, recovery_timeout_sec=0)
    b.record_failure()
    assert b.state == CircuitState.OPEN
    assert b.allow() is True  # recovery_timeout 0 → half-open
    b.record_success()
    assert b.state == CircuitState.CLOSED


def test_call_with_breaker_propagates_and_trips():
    b = CircuitBreaker(name="t3", failure_threshold=1)

    def boom() -> None:
        raise ValueError("x")

    with pytest.raises(ValueError):
        call_with_breaker(b, boom)
    assert b.state == CircuitState.OPEN
    with pytest.raises(RuntimeError, match="circuit_open"):
        call_with_breaker(b, lambda: 1)


def test_backoff_bounded():
    v = backoff_with_jitter(10, base_sec=1.0, max_sec=5.0, jitter_ratio=0.1)
    assert 0 <= v <= 5.5
