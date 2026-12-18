"""Exponential backoff with full jitter."""

from __future__ import annotations

import os
import random

BASE_SEC = float(os.getenv("AIHUB_TASK_BACKOFF_BASE_SEC", "1"))
MAX_SEC = float(os.getenv("AIHUB_TASK_BACKOFF_MAX_SEC", "300"))


def next_delay_sec(attempt: int, *, base: float = BASE_SEC, cap: float = MAX_SEC) -> float:
    """Full jitter: random in [0, min(cap, base * 2^(attempt-1))]."""
    exp = max(0, int(attempt) - 1)
    ceiling = min(cap, base * (2**exp))
    return random.uniform(0.0, ceiling) if ceiling > 0 else 0.0


def next_run_at(now: float, attempt: int, **kwargs: float) -> float:
    return now + next_delay_sec(attempt, **kwargs)
