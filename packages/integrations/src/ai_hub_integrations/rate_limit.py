"""Simple retry/backoff helpers for connector HTTP."""

from __future__ import annotations

import asyncio
import random
from collections.abc import Awaitable, Callable
from typing import TypeVar

T = TypeVar("T")


async def with_backoff(
    fn: Callable[[], Awaitable[T]],
    *,
    retries: int = 3,
    base_delay: float = 0.4,
    retry_on: Callable[[BaseException], bool] | None = None,
) -> T:
    last: BaseException | None = None
    for attempt in range(retries + 1):
        try:
            return await fn()
        except BaseException as exc:  # noqa: BLE001
            last = exc
            if attempt >= retries:
                break
            if retry_on and not retry_on(exc):
                raise
            delay = base_delay * (2**attempt) + random.uniform(0, 0.2)
            await asyncio.sleep(delay)
    assert last is not None
    raise last
