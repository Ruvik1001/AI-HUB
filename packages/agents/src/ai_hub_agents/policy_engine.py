"""Unified tool permission decisions — default DENY."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from ai_hub_agents.op_categories import OpCategory, classify_command, requires_approval

# Explicit allowlist — anything else is DENY.
ALLOWED_TOOLS = frozenset(
    {
        "ssh_run",
        "ssh_docker_ps",
        "ssh_docker_images",
        "ssh_df",
        "ssh_free",
        "ssh_uptime",
        "ssh_systemctl_status",
        "local_read",
        "local_list",
        "local_grep",
        "local_glob",
        "local_tree",
        "local_write",
        "local_run",
        "local_apply_patch",
        "device_deliver",
        "web_fetch",
        "http_request",
        "memory_save",
        "skills_list",
        "skills_apply",
        "doc_create",
        "hub_file_write",
        "hub_file_read",
        "media_search",
        "media_fetch",
        "brand_extract",
        "telegram_send",
    }
)

READ_LOCAL = frozenset({"local_read", "local_list", "local_grep", "local_glob", "local_tree"})
WRITE_LOCAL = frozenset({"local_write", "local_run", "local_apply_patch", "device_deliver"})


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
    tool = (req.tool or "").strip()

    if not tool:
        return PolicyResult(Decision.DENY, "unknown", "missing_tool")

    # MCP tools use mcp.<server>.<tool> — require grant list (full id, bare name, or *)
    if tool.startswith("mcp."):
        grants = req.granted_tools or []
        bare = tool.rsplit(".", 1)[-1]
        if tool not in grants and bare not in grants and "*" not in grants:
            return PolicyResult(Decision.DENY, "privileged", "mcp_grant_missing")
        if role == "viewer":
            return PolicyResult(Decision.DENY, "privileged", "viewer_denied")
        return PolicyResult(Decision.ALLOW, "privileged", "mcp_granted")

    if tool not in ALLOWED_TOOLS:
        return PolicyResult(Decision.DENY, "unknown", "tool_not_allowlisted")

    if tool.startswith("ssh_") or tool == "ssh_run":
        # Operator mode does NOT bypass role — still need owner/admin
        if role not in {"owner", "admin"}:
            return PolicyResult(Decision.DENY, "privileged", "role_not_operator_eligible")
        if not req.operator_mode and tool == "ssh_run":
            return PolicyResult(Decision.DENY, "privileged", "operator_mode_required")
        # Structured read-only SSH ops allowed for owner/admin even without operator_mode
        if tool.startswith("ssh_") and tool != "ssh_run":
            return PolicyResult(Decision.ALLOW, "read_only", "structured_ssh_read")
        cat = classify_command(req.command) if req.command else OpCategory.PRIVILEGED
        if cat == OpCategory.BANNED:
            return PolicyResult(Decision.DENY, cat.value, "hard_banned")
        if requires_approval(cat):
            return PolicyResult(Decision.REQUIRE_APPROVAL, cat.value, "needs_human_approval")
        return PolicyResult(Decision.ALLOW, cat.value, "ssh_allowed")

    if tool in WRITE_LOCAL:
        if role == "viewer":
            return PolicyResult(Decision.DENY, "privileged", "viewer_cannot_write")
        return PolicyResult(Decision.ALLOW, "reversible", "local_write_allowed")

    if tool in READ_LOCAL:
        return PolicyResult(Decision.ALLOW, "read_only", "local_read_allowed")

    if role == "viewer" and tool in {"hub_file_write", "doc_create", "memory_save"}:
        return PolicyResult(Decision.DENY, "privileged", "viewer_denied")

    if tool in ALLOWED_TOOLS:
        return PolicyResult(Decision.ALLOW, "read_only", "allowlisted")

    return PolicyResult(Decision.DENY, "unknown", "default_deny")
