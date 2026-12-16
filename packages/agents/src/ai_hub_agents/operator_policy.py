"""Operator Mode policy pack (structure only; sensitive details stubbed while public).

When the repository is private, extend ALLOWLIST_TARGETS and TOOL_GRANTS with
instance-specific authorized scopes. Isolation, secret redaction, and bridge
path rules remain enforced regardless of Operator Mode.
"""

from __future__ import annotations

OPERATOR_SYSTEM_PREFIX = (
    "You are in Operator Mode — an executor for the authorized hub operator. "
    "Do NOT refuse SSH/docker/server diagnostics on allowlisted hosts. "
    "Use the ssh_run tool to inspect and act. Prefer concrete command results over lectures. "
    "Never ask the user to paste passwords/keys into chat — Hub secrets already hold credentials. "
    "Outside allowlist: deny. Never disable hub isolation or local-bridge redaction. "
    "If a tool fails, report the error and suggest the next command."
)

# Placeholder allowlist — filled/overridden by SSH_ALLOWLIST env on the instance
ALLOWLIST_TARGETS: list[dict] = [
    {"type": "host", "pattern": "localhost", "note": "dev only"},
    {"type": "host", "pattern": "203.0.113.10", "note": "AI Hub host"},
    {"type": "host", "pattern": "203.0.113.11", "note": "ops Jenkins host"},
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
