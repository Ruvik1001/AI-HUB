"""Structured Operator command categories (beyond regex-only)."""

from __future__ import annotations

import re
from enum import Enum

from ai_hub_agents.approvals import is_dangerous_command, is_hard_banned


class OpCategory(str, Enum):
    READ_ONLY = "read_only"
    REVERSIBLE = "reversible"
    PRIVILEGED = "privileged"
    DESTRUCTIVE = "destructive"
    BANNED = "banned"


_READ = re.compile(
    r"(?ix)^\s*("
    r"docker\s+(ps|images|inspect|logs|stats|top|port|version|info|compose\s+(ps|logs|config|images))\b"
    r"|systemctl\s+(status|is-active|is-enabled|list-units|cat|show)\b"
    r"|journalctl\b|df\b|du\b|free\b|uptime\b|uname\b|hostname\b|whoami\b|id\b"
    r"|ls\b|cat\b|head\b|tail\b|wc\b|grep\b|find\b|stat\b|file\b|pwd\b"
    r"|ip\s+(a|addr|link|route)\b|ss\b|netstat\b|ping\s+-c\b"
    r"|git\s+(status|log|diff|show|branch|remote)\b"
    r")",
)

_REVERSIBLE = re.compile(
    r"(?ix)\b("
    r"docker\s+(start|unpause|pull)\b"
    r"|systemctl\s+(start|reload)\b"
    r"|git\s+(fetch|checkout|switch|stash\s+pop)\b"
    r")",
)

_PRIVILEGED = re.compile(
    r"(?ix)\b("
    r"docker\s+(run|exec|build|compose\s+up|compose\s+build)\b"
    r"|systemctl\s+(restart|reload-or-restart)\b"
    r"|apt(-get)?\s+(install|update)\b|yum\s+install\b|dnf\s+install\b"
    r")",
)


def classify_command(command: str) -> OpCategory:
    cmd = (command or "").strip()
    if not cmd:
        return OpCategory.READ_ONLY
    if is_hard_banned(cmd):
        return OpCategory.BANNED
    if is_dangerous_command(cmd):
        return OpCategory.DESTRUCTIVE
    if _PRIVILEGED.search(cmd):
        return OpCategory.PRIVILEGED
    if _REVERSIBLE.search(cmd):
        return OpCategory.REVERSIBLE
    if _READ.search(cmd):
        return OpCategory.READ_ONLY
    # Unknown shell → treat as privileged (needs operator mode; may still run if approved path)
    return OpCategory.PRIVILEGED


def requires_approval(category: OpCategory) -> bool:
    return category in {OpCategory.DESTRUCTIVE, OpCategory.PRIVILEGED}
