"""Authorization port — LLM never grants authority; adapters enforce RBAC/grants."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class Principal:
    tenant_id: str
    user_id: str | None
    role: str
    actor_type: str = "user"  # user|system|worker|integration
    project_id: str | None = None


@dataclass(frozen=True)
class AuthzDecision:
    allowed: bool
    reason: str
    decision_id: str | None = None


class AuthzPort(Protocol):
    def authorize(
        self,
        principal: Principal,
        *,
        action: str,
        resource: str | None = None,
    ) -> AuthzDecision: ...
