"""Public facade — Identity, Audit, Observability, shared ports.

Consumers (apps/other packages) SHOULD import from here, not from internal modules.
Does not export SQLAlchemy ``Base`` / ORM entity classes as the primary contract.
"""

from __future__ import annotations

from ai_hub_core.adapters.audit_sql import SqlAuditAdapter
from ai_hub_core.adapters.authz_role import RoleAuthzAdapter
from ai_hub_core.auth import create_token, decode_token, hash_password, verify_password
from ai_hub_core.contracts import EVENT_SCHEMA_VERSION, EventEnvelope, assert_compatible
from ai_hub_core.ports import (
    AuditPort,
    AuditRecord,
    AuthzDecision,
    AuthzPort,
    CostDecision,
    CostLimitPort,
    Principal,
    TimeoutBudget,
    TimeoutPort,
)
from ai_hub_core.ports.nulls import AllowAllAuthz, NoopAudit, UnlimitedCost, WallClockTimeout
from ai_hub_core.tool_markup import (
    extract_tool_calls_from_content,
    looks_like_tool_markup,
    strip_tool_markup,
)

__all__ = [
    # Identity (authn primitives)
    "create_token",
    "decode_token",
    "hash_password",
    "verify_password",
    # Ports
    "Principal",
    "AuthzPort",
    "AuthzDecision",
    "AuditPort",
    "AuditRecord",
    "CostLimitPort",
    "CostDecision",
    "TimeoutPort",
    "TimeoutBudget",
    "AllowAllAuthz",
    "NoopAudit",
    "UnlimitedCost",
    "WallClockTimeout",
    "RoleAuthzAdapter",
    "SqlAuditAdapter",
    # Contracts
    "EventEnvelope",
    "EVENT_SCHEMA_VERSION",
    "assert_compatible",
    # Shared tool markup (Model Gateway helper; owned by core)
    "extract_tool_calls_from_content",
    "looks_like_tool_markup",
    "strip_tool_markup",
]
