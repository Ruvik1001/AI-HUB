"""Skill permission declarations — skills must not silently gain FS/secrets access."""

from __future__ import annotations

from dataclasses import dataclass, field

ALLOWED_PERMISSIONS = frozenset(
    {
        "prompt",
        "memory.read",
        "memory.write",
        "project.read",
        "local.read",
        "local.write",
        "ssh.run",
        "mcp.invoke",
        "network.fetch",
    }
)


@dataclass
class SkillManifest:
    id: str
    name: str
    version: str = "0.1.0"
    permissions: list[str] = field(default_factory=lambda: ["prompt"])
    requires_tools: list[str] = field(default_factory=list)


def validate_manifest(data: dict) -> tuple[SkillManifest | None, list[str]]:
    errors: list[str] = []
    sid = str(data.get("id") or "").strip()
    name = str(data.get("name") or "").strip()
    if not sid:
        errors.append("missing id")
    if not name:
        errors.append("missing name")
    perms = list(data.get("permissions") or ["prompt"])
    for p in perms:
        if p not in ALLOWED_PERMISSIONS:
            errors.append(f"unknown permission: {p}")
    # Dangerous combo checks
    if "ssh.run" in perms and "prompt" not in perms:
        errors.append("ssh.run requires prompt permission declared")
    if errors:
        return None, errors
    return (
        SkillManifest(
            id=sid,
            name=name,
            version=str(data.get("version") or "0.1.0"),
            permissions=perms,
            requires_tools=list(data.get("requires_tools") or []),
        ),
        [],
    )
