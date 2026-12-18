"""Skill permission declarations — advisory only; never expand runtime authz."""

from __future__ import annotations

from ai_hub_skills.manifest import SkillManifest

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


def validate_permissions(perms: list[str]) -> list[str]:
    errors: list[str] = []
    for p in perms:
        if p not in ALLOWED_PERMISSIONS:
            errors.append(f"unknown permission: {p}")
    if "ssh.run" in perms and "prompt" not in perms:
        errors.append("ssh.run requires prompt permission declared")
    return errors


def validate_manifest(data: dict) -> tuple[SkillManifest | None, list[str]]:
    """Backward-compatible helper used by tests."""
    errors: list[str] = []
    try:
        perms = list(data.get("permissions") or ["prompt"])
        errors.extend(validate_permissions(perms))
        if errors:
            return None, errors
        # normalize triggers list → TriggerSpec
        raw = dict(data)
        tr = raw.get("triggers")
        if isinstance(tr, list):
            raw["triggers"] = {"include": tr, "exclude": []}
        m = SkillManifest.model_validate(raw)
        return m, []
    except Exception as exc:  # noqa: BLE001
        return None, [str(exc)]
