"""MCP authorization — canonical context + grant matching (execution-time source of truth).

Scope IDs from tool arguments / model output are never trusted; callers must build
``McpAuthzContext`` from authenticated identity and verified memberships.
"""

from __future__ import annotations

import secrets
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Iterable

# Keys stripped from MCP tool arguments before side effect (cannot alter authz scope).
SCOPE_SPOOF_KEYS = frozenset(
    {
        "hub_id",
        "tenant_id",
        "tenant",
        "project_id",
        "user_id",
        "role",
        "grant_id",
        "authz",
        "scope",
    }
)

# Public deny message — does not reveal whether a resource exists cross-tenant.
SAFE_DENY_MESSAGE = "not_authorized"

REASON_GRANT_MISSING = "mcp_grant_missing"
REASON_GRANT_EXPIRED = "mcp_grant_expired"
REASON_GRANT_REVOKED = "mcp_grant_revoked"
REASON_PROJECT_MISMATCH = "mcp_project_mismatch"
REASON_PROJECT_REQUIRED = "mcp_project_context_required"
REASON_USER_MISMATCH = "mcp_user_mismatch"
REASON_ROLE_MISMATCH = "mcp_role_mismatch"
REASON_TOOL_DENIED = "mcp_tool_denied"
REASON_VIEWER_DENIED = "mcp_viewer_denied"
REASON_SERVER_NOT_FOUND = "mcp_server_not_found"
REASON_SERVER_DISABLED = "mcp_server_disabled"
REASON_APPROVAL_REQUIRED = "mcp_approval_required"
REASON_HUB_MISMATCH = "mcp_hub_mismatch"
REASON_INVALID_SUBJECT = "mcp_grant_invalid_subject"
REASON_ALLOWED = "mcp_granted"


@dataclass(frozen=True)
class McpAuthzContext:
    """Server-built authorization context. Never construct from tool args."""

    hub_id: str
    user_id: uuid.UUID
    role: str
    project_id: uuid.UUID | None = None
    # Optional service identity marker (role may be "service")
    identity_kind: str = "user"  # user | service

    def normalized_role(self) -> str:
        return (self.role or "").strip().lower()


@dataclass
class AuthzDecision:
    allowed: bool
    reason_code: str
    decision_id: str = field(default_factory=lambda: secrets.token_hex(8))
    matching_grant_ids: list[str] = field(default_factory=list)
    requires_approval: bool = False
    message: str = SAFE_DENY_MESSAGE

    def to_audit_details(self) -> dict[str, Any]:
        return {
            "decision_id": self.decision_id,
            "reason_code": self.reason_code,
            "allowed": self.allowed,
            "matching_grant_ids": list(self.matching_grant_ids)[:16],
            "requires_approval": self.requires_approval,
        }


def strip_scope_spoof_keys(arguments: dict | None) -> dict[str, Any]:
    """Remove identity/scope keys from tool arguments (fail-closed hygiene)."""
    out: dict[str, Any] = {}
    for k, v in (arguments or {}).items():
        if str(k).lower() in SCOPE_SPOOF_KEYS:
            continue
        out[k] = v
    return out


def _as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def grant_is_active(grant: Any, *, now: datetime | None = None) -> tuple[bool, str | None]:
    """Return (active, deny_reason_if_inactive)."""
    now = now or datetime.now(timezone.utc)
    revoked = getattr(grant, "revoked_at", None)
    if revoked is not None:
        return False, REASON_GRANT_REVOKED
    expires = _as_utc(getattr(grant, "expires_at", None))
    if expires is not None and expires <= now:
        return False, REASON_GRANT_EXPIRED
    return True, None


def grant_subject_matches(grant: Any, ctx: McpAuthzContext) -> tuple[bool, str | None]:
    """AND semantics for role + user when set. Both null is legacy tenant audience."""
    g_user = getattr(grant, "user_id", None)
    g_role = (getattr(grant, "role", None) or "").strip().lower() or None
    if g_user is not None and g_user != ctx.user_id:
        return False, REASON_USER_MISMATCH
    if g_role is not None and g_role != ctx.normalized_role():
        return False, REASON_ROLE_MISMATCH
    return True, None


def grant_project_matches(grant: Any, ctx: McpAuthzContext) -> tuple[bool, str | None]:
    """
    project_id NULL → tenant-wide (matches any project context).
    project_id set → exact match required; missing ctx.project_id → fail closed.
    """
    g_proj = getattr(grant, "project_id", None)
    if g_proj is None:
        return True, None
    if ctx.project_id is None:
        return False, REASON_PROJECT_REQUIRED
    if ctx.project_id != g_proj:
        return False, REASON_PROJECT_MISMATCH
    return True, None


def tool_permitted_by_grant(grant: Any, tool: str) -> tuple[bool, str | None]:
    bare = tool.rsplit(".", 1)[-1] if tool else tool
    deny = list(getattr(grant, "tool_deny", None) or [])
    if "*" in deny or tool in deny or bare in deny:
        return False, REASON_TOOL_DENIED
    allow = list(getattr(grant, "tool_allow", None) or [])
    if "*" in allow or tool in allow or bare in allow:
        return True, None
    return False, REASON_GRANT_MISSING


def evaluate_grants_for_tool(
    grants: Iterable[Any],
    *,
    ctx: McpAuthzContext,
    tool: str,
    now: datetime | None = None,
) -> AuthzDecision:
    """Deny-by-default. Any matching deny wins. Viewer always denied for MCP invoke."""
    now = now or datetime.now(timezone.utc)
    role = ctx.normalized_role()
    if role == "viewer":
        return AuthzDecision(False, REASON_VIEWER_DENIED)

    candidates: list[Any] = []
    last_miss = REASON_GRANT_MISSING
    for g in grants:
        active, why = grant_is_active(g, now=now)
        if not active:
            last_miss = why or last_miss
            continue
        ok_subj, why = grant_subject_matches(g, ctx)
        if not ok_subj:
            last_miss = why or last_miss
            continue
        ok_proj, why = grant_project_matches(g, ctx)
        if not ok_proj:
            last_miss = why or last_miss
            continue
        candidates.append(g)

    if not candidates:
        return AuthzDecision(False, last_miss)

    # Deny overrides allow across matching grants
    for g in candidates:
        deny = list(getattr(g, "tool_deny", None) or [])
        bare = tool.rsplit(".", 1)[-1] if tool else tool
        if "*" in deny or tool in deny or bare in deny:
            return AuthzDecision(
                False,
                REASON_TOOL_DENIED,
                matching_grant_ids=[str(getattr(g, "id", ""))],
            )

    matched: list[str] = []
    for g in candidates:
        ok, _ = tool_permitted_by_grant(g, tool)
        if ok:
            matched.append(str(getattr(g, "id", "")))
    if not matched:
        return AuthzDecision(False, REASON_GRANT_MISSING)

    return AuthzDecision(True, REASON_ALLOWED, matching_grant_ids=matched)


def validate_grant_subject(*, role: str | None, user_id: uuid.UUID | None) -> str | None:
    """New grants must bind role and/or user (no anonymous hub-wide subject)."""
    if role and str(role).strip():
        return None
    if user_id is not None:
        return None
    return REASON_INVALID_SUBJECT
