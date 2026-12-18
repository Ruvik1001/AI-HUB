"""Circuit breaker for remote MCP (HTTP/SSE) — process-local, bounded."""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass

from ai_hub_mcp_manager.errors import McpRuntimeError

_LOCK = threading.Lock()
_BREAKERS: dict[str, CircuitBreaker] = {}


@dataclass
class CircuitBreaker:
    """Simple closed → open → half-open breaker."""

    key: str
    failure_threshold: int = 5
    open_seconds: float = 30.0
    half_open_max: int = 1
    failures: int = 0
    opened_at: float | None = None
    half_open_probes: int = 0
    state: str = "closed"  # closed | open | half_open

    def before_call(self) -> None:
        now = time.monotonic()
        if self.state == "open":
            if self.opened_at is not None and (now - self.opened_at) >= self.open_seconds:
                self.state = "half_open"
                self.half_open_probes = 0
            else:
                raise McpRuntimeError(
                    "mcp_circuit_open",
                    "MCP server circuit open; retries suppressed",
                    retryable=True,
                    details={"key": self.key, "open_seconds": self.open_seconds},
                )
        if self.state == "half_open":
            if self.half_open_probes >= self.half_open_max:
                raise McpRuntimeError(
                    "mcp_circuit_open",
                    "MCP circuit half-open probe limit",
                    retryable=True,
                    details={"key": self.key},
                )
            self.half_open_probes += 1

    def record_success(self) -> None:
        self.failures = 0
        self.half_open_probes = 0
        self.opened_at = None
        self.state = "closed"

    def record_failure(self) -> None:
        self.failures += 1
        if self.state == "half_open" or self.failures >= self.failure_threshold:
            self.state = "open"
            self.opened_at = time.monotonic()


def circuit_for(server_key: str, *, failure_threshold: int = 5, open_seconds: float = 30.0) -> CircuitBreaker:
    with _LOCK:
        b = _BREAKERS.get(server_key)
        if b is None:
            b = CircuitBreaker(
                key=server_key,
                failure_threshold=failure_threshold,
                open_seconds=open_seconds,
            )
            _BREAKERS[server_key] = b
        return b


def reset_circuits() -> None:
    """Tests only."""
    with _LOCK:
        _BREAKERS.clear()
