"""Hard caps for chat/orchestrator runs (prevent unbounded agent loops)."""

from __future__ import annotations

import os
import time
import uuid
from dataclasses import dataclass, field


@dataclass
class RunLimits:
    max_iterations: int = 12
    max_tool_calls: int = 40
    max_wall_sec: float = 180.0
    max_usd: float = 1.0


@dataclass
class RunRecord:
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    hub_id: str = ""
    user_id: str = ""
    started_at: float = field(default_factory=time.time)
    iterations: int = 0
    tool_calls: int = 0
    cost_usd: float = 0.0
    cancelled: bool = False
    limits: RunLimits = field(default_factory=RunLimits)

    def bump_iteration(self) -> None:
        self.iterations += 1

    def bump_tools(self, n: int = 1) -> None:
        self.tool_calls += n

    def add_cost(self, usd: float) -> None:
        self.cost_usd += float(usd or 0)

    def stop_reason(self) -> str | None:
        if self.cancelled:
            return "cancelled"
        if self.iterations >= self.limits.max_iterations:
            return "max_iterations"
        if self.tool_calls >= self.limits.max_tool_calls:
            return "max_tool_calls"
        if (time.time() - self.started_at) >= self.limits.max_wall_sec:
            return "max_wall_time"
        if self.cost_usd >= self.limits.max_usd:
            return "max_budget"
        return None


def limits_from_env() -> RunLimits:
    return RunLimits(
        max_iterations=int(os.getenv("AIHUB_MAX_ITERATIONS", "12")),
        max_tool_calls=int(os.getenv("AIHUB_MAX_TOOL_CALLS", "40")),
        max_wall_sec=float(os.getenv("AIHUB_MAX_WALL_SEC", "180")),
        max_usd=float(os.getenv("AIHUB_MAX_RUN_USD", "1.0")),
    )
