"""Role-based AuthzPort — coarse allow; fine-grained MCP/project grants stay in their owners."""

from __future__ import annotations

import uuid

from ai_hub_core.ports.authz import AuthzDecision, AuthzPort, Principal

# Hub-wide actions that require elevated roles
_ADMIN_ACTIONS = frozenset(
    {
        "hub.lockdown",
        "hub.settings.write",
        "user.invite",
        "grant.manage",
        "audit.read_all",
    }
)


class RoleAuthzAdapter(AuthzPort):
    def authorize(
        self,
        principal: Principal,
        *,
        action: str,
        resource: str | None = None,
    ) -> AuthzDecision:
        _ = resource
        role = (principal.role or "").lower()
        if action in _ADMIN_ACTIONS and role not in {"owner", "admin"}:
            return AuthzDecision(
                allowed=False,
                reason=f"role_{role}_denied_{action}",
                decision_id=str(uuid.uuid4()),
            )
        if role in {"owner", "admin", "member", "viewer", "system", "worker"}:
            # viewer: read-ish only when action ends with .read / .list
            if role == "viewer" and not (
                action.endswith(".read")
                or action.endswith(".list")
                or action.startswith("conversation.")
            ):
                return AuthzDecision(
                    allowed=False,
                    reason="viewer_write_denied",
                    decision_id=str(uuid.uuid4()),
                )
            return AuthzDecision(allowed=True, reason="role_ok", decision_id=str(uuid.uuid4()))
        return AuthzDecision(
            allowed=False,
            reason="unknown_role",
            decision_id=str(uuid.uuid4()),
        )
