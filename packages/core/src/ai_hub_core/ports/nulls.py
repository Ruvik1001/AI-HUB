"""Null / allow-all adapters for tests and bootstrap composition."""

from __future__ import annotations

import time
import uuid

from ai_hub_core.ports.audit import AuditPort, AuditRecord
from ai_hub_core.ports.authz import AuthzDecision, AuthzPort, Principal
from ai_hub_core.ports.cost import CostDecision, CostLimitPort
from ai_hub_core.ports.timeout import TimeoutBudget, TimeoutPort


class AllowAllAuthz(AuthzPort):
    def authorize(
        self,
        principal: Principal,
        *,
        action: str,
        resource: str | None = None,
    ) -> AuthzDecision:
        return AuthzDecision(allowed=True, reason="allow_all", decision_id=str(uuid.uuid4()))


class NoopAudit(AuditPort):
    def record(self, event: AuditRecord) -> None:
        return None


class UnlimitedCost(CostLimitPort):
    def check(
        self,
        *,
        tenant_id: str,
        project_id: str | None,
        estimated_units: float,
        category: str = "llm",
    ) -> CostDecision:
        return CostDecision(allowed=True, reason="unlimited", estimated_units=estimated_units)

    def record_usage(
        self,
        *,
        tenant_id: str,
        project_id: str | None,
        units: float,
        category: str = "llm",
        metadata: dict | None = None,
    ) -> None:
        return None


class WallClockTimeout(TimeoutPort):
    def start(self, *, total_seconds: float) -> TimeoutBudget:
        deadline = time.monotonic() + total_seconds
        return TimeoutBudget(
            total_seconds=total_seconds,
            remaining_seconds=total_seconds,
            deadline_monotonic=deadline,
        )

    def remaining(self, budget: TimeoutBudget) -> TimeoutBudget:
        if budget.deadline_monotonic is None:
            return budget
        left = max(0.0, budget.deadline_monotonic - time.monotonic())
        return TimeoutBudget(
            total_seconds=budget.total_seconds,
            remaining_seconds=left,
            deadline_monotonic=budget.deadline_monotonic,
        )

    def expired(self, budget: TimeoutBudget) -> bool:
        return self.remaining(budget).remaining_seconds <= 0.0
