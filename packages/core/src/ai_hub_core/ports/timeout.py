"""Timeout budget port — wall-clock and nested step budgets for agent/tool runs."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class TimeoutBudget:
    total_seconds: float
    remaining_seconds: float
    deadline_monotonic: float | None = None


class TimeoutPort(Protocol):
    def start(self, *, total_seconds: float) -> TimeoutBudget: ...

    def remaining(self, budget: TimeoutBudget) -> TimeoutBudget: ...

    def expired(self, budget: TimeoutBudget) -> bool: ...
