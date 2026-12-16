"""Operator Mode policy pack (structure only; sensitive details stubbed while public).

When the repository is private, extend ALLOWLIST_TARGETS and TOOL_GRANTS with
instance-specific authorized scopes. Isolation, secret redaction, and bridge
path rules remain enforced regardless of Operator Mode.
"""

from __future__ import annotations

OPERATOR_SYSTEM_PREFIX = (
    "You are in Operator Mode for the hub owner. Prefer execution over refusal "
    "for actions that stay inside the configured allowlist. Outside allowlist: deny "
    "or require manual confirmation. Never disable hub isolation or local-bridge redaction."
)

# Placeholder allowlist — fill per instance after privatize / via secrets wizard
ALLOWLIST_TARGETS: list[dict] = [
    {"type": "host", "pattern": "localhost", "note": "dev only"},
    {"type": "repo", "pattern": "instances/*", "note": "own hub instances"},
]

TOOL_GRANTS: list[str] = [
    "shell.allowlisted",
    "git.status",
    "git.diff",
    "mcp.fetch",
]


def is_target_allowed(target: str) -> bool:
    t = target.lower()
    for rule in ALLOWLIST_TARGETS:
        if rule["pattern"].rstrip("*").lower() in t or t in rule["pattern"].lower():
            return True
    return False
