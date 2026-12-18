"""Bounded retries with jitter — connect/discover only; never non-idempotent tool calls."""

from __future__ import annotations

import asyncio
import random
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import TypeVar

from ai_hub_mcp_manager.errors import McpRuntimeError

T = TypeVar("T")


@dataclass(frozen=True)
class RetryPolicy:
    max_attempts: int = 3
    base_delay_seconds: float = 0.2
    max_delay_seconds: float = 2.0
    # Only retry these error codes (network / timeout on connect path)
    retryable_codes: frozenset[str] = frozenset(
        {
            "connect_failed",
            "dns_failed",
            "mcp_timeout",
            "mcp_connect_timeout",
            "mcp_initialize_timeout",
            "mcp_circuit_open",
        }
    )


async def with_bounded_retry(
    fn: Callable[[], Awaitable[T]],
    *,
    policy: RetryPolicy | None = None,
    operation: str = "connect",
    allow_retry: bool = True,
) -> T:
    """Retry *idempotent* operations only. Tool invoke must pass allow_retry=False unless idempotent."""
    pol = policy or RetryPolicy()
    if not allow_retry:
        return await fn()

    last_exc: BaseException | None = None
    attempts = max(1, int(pol.max_attempts))
    for attempt in range(1, attempts + 1):
        try:
            return await fn()
        except McpRuntimeError as exc:
            last_exc = exc
            if not exc.error.retryable or exc.error.code not in pol.retryable_codes:
                raise
            if attempt >= attempts:
                raise
            delay = min(
                pol.max_delay_seconds,
                pol.base_delay_seconds * (2 ** (attempt - 1)),
            )
            delay *= 0.5 + random.random()  # full jitter
            await asyncio.sleep(delay)
        except (TimeoutError, ConnectionError, OSError) as exc:
            last_exc = exc
            if attempt >= attempts:
                raise McpRuntimeError(
                    "connect_failed",
                    f"{operation} failed after {attempts} attempts: {exc}"[:400],
                    retryable=False,
                ) from exc
            delay = min(
                pol.max_delay_seconds,
                pol.base_delay_seconds * (2 ** (attempt - 1)),
            )
            delay *= 0.5 + random.random()
            await asyncio.sleep(delay)
    assert last_exc is not None
    raise last_exc
