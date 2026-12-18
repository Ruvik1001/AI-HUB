"""Cost / quota port — application checks before expensive model or tool work."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class CostDecision:
    allowed: bool
    reason: str
    estimated_units: float = 0.0
    remaining_budget: float | None = None


class CostLimitPort(Protocol):
    def check(
        self,
        *,
        tenant_id: str,
        project_id: str | None,
        estimated_units: float,
        category: str = "llm",
    ) -> CostDecision: ...

    def record_usage(
        self,
        *,
        tenant_id: str,
        project_id: str | None,
        units: float,
        category: str = "llm",
        metadata: dict | None = None,
    ) -> None: ...
