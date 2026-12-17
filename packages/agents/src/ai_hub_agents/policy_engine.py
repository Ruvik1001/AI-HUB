"""Unified tool permission decisions (Operator / MCP / Skills / Coding)."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from ai_hub_agents.op_categories import OpCategory, classify_command, requires_approval


class Decision(str, Enum):
    ALLOW = "allow"
    DENY = "deny"
    REQUIRE_APPROVAL = "require_approval"


@dataclass
class PolicyRequest:
    hub_id: str
    user_id: str
    role: str
    tool: str
    action: str = "invoke"
    resource: str = ""
    command: str = ""
    operator_mode: bool = False
    granted_tools: list[str] | None = None


@dataclass
class PolicyResult:
    decision: Decision
    category: str
    reason: str


def evaluate(req: PolicyRequest) -> PolicyResult:
    role = (req.role or "viewer").lower()
    tool = req.tool

    if tool == "ssh_run" or tool.startswith("ssh_"):
        if not req.operator_mode and role not in {"owner", "admin"}:
            return PolicyResult(Decision.DENY, "privileged", "operator_or_admin_required")
        cat = classify_command(req.command) if req.command else OpCategory.PRIVILEGED
        if cat == OpCategory.BANNED:
            return PolicyResult(Decision.DENY, cat.value, "hard_banned")
        if requires_approval(cat):
            return PolicyResult(Decision.REQUIRE_APPROVAL, cat.value, "needs_human_approval")
        return PolicyResult(Decision.ALLOW, cat.value, "read_or_safe")

    if tool.startswith("mcp."):
        grants = req.granted_tools or []
        short = tool.split(".", 1)[-1]
        if short not in grants and "*" not in grants:
            return PolicyResult(Decision.DENY, "privileged", "mcp_grant_missing")
        return PolicyResult(Decision.ALLOW, "privileged", "mcp_granted")

    if tool.startswith("local_") and tool in {
        "local_write",
        "local_run",
        "local_apply_patch",
    }:
        if role == "viewer":
            return PolicyResult(Decision.DENY, "privileged", "viewer_cannot_write")
        return PolicyResult(Decision.ALLOW, "reversible", "local_write_allowed")

    return PolicyResult(Decision.ALLOW, "read_only", "default_allow")
