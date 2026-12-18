"""Per-project skill pinning, deprecation, and rollback helpers."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from ai_hub_skills.catalog import SkillCatalog
from ai_hub_skills.manifest import SkillStatus


@dataclass
class SkillPin:
    skill_id: str
    version: str
    reason: str = ""
    pinned_at: str | None = None


@dataclass
class ProjectSkillPolicy:
    """Project-level pins and deprecation overrides."""

    project_id: str
    pins: dict[str, SkillPin] = field(default_factory=dict)
    disabled: list[str] = field(default_factory=list)
    deprecated_overrides: dict[str, str] = field(default_factory=dict)  # id → replacement
    allow_unpinned_latest: bool = True

    def pin(self, skill_id: str, version: str, *, reason: str = "") -> None:
        self.pins[skill_id] = SkillPin(skill_id=skill_id, version=version, reason=reason)

    def unpin(self, skill_id: str) -> None:
        self.pins.pop(skill_id, None)

    def resolve_version(self, skill_id: str, catalog_version: str) -> str:
        pin = self.pins.get(skill_id)
        return pin.version if pin else catalog_version

    def is_disabled(self, skill_id: str) -> bool:
        return skill_id in self.disabled

    def replacement_for(self, skill_id: str) -> str | None:
        return self.deprecated_overrides.get(skill_id)

    def to_dict(self) -> dict[str, Any]:
        return {
            "project_id": self.project_id,
            "pins": {
                k: {"skill_id": v.skill_id, "version": v.version, "reason": v.reason, "pinned_at": v.pinned_at}
                for k, v in self.pins.items()
            },
            "disabled": list(self.disabled),
            "deprecated_overrides": dict(self.deprecated_overrides),
            "allow_unpinned_latest": self.allow_unpinned_latest,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ProjectSkillPolicy:
        pins_raw = data.get("pins") or {}
        pins: dict[str, SkillPin] = {}
        for k, v in pins_raw.items():
            if isinstance(v, dict):
                pins[k] = SkillPin(
                    skill_id=str(v.get("skill_id") or k),
                    version=str(v.get("version") or ""),
                    reason=str(v.get("reason") or ""),
                    pinned_at=v.get("pinned_at"),
                )
            else:
                pins[k] = SkillPin(skill_id=k, version=str(v))
        return cls(
            project_id=str(data.get("project_id") or "default"),
            pins=pins,
            disabled=list(data.get("disabled") or []),
            deprecated_overrides=dict(data.get("deprecated_overrides") or {}),
            allow_unpinned_latest=bool(data.get("allow_unpinned_latest", True)),
        )


def load_project_policy(path: Path) -> ProjectSkillPolicy:
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return ProjectSkillPolicy.from_dict(data if isinstance(data, dict) else {})


def save_project_policy(policy: ProjectSkillPolicy, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(policy.to_dict(), sort_keys=False, allow_unicode=True), encoding="utf-8")


def deprecate_skill(
    catalog: SkillCatalog,
    skill_id: str,
    *,
    replaced_by: str | None = None,
) -> dict[str, Any]:
    """Mark skill deprecated in-memory; catalog reload still owns disk manifests."""
    pkg = catalog.get_package(skill_id)
    if not pkg:
        return {"ok": False, "error": "skill_not_found"}
    pkg.manifest = pkg.manifest.model_copy(
        update={
            "status": SkillStatus.DEPRECATED,
            "changelog": (pkg.manifest.changelog or "") + f"\nDeprecated; replaced_by={replaced_by or 'none'}",
        }
    )
    return {"ok": True, "skill_id": skill_id, "status": "deprecated", "replaced_by": replaced_by}


def rollback_pin(policy: ProjectSkillPolicy, skill_id: str, previous_version: str, *, reason: str = "rollback") -> SkillPin:
    policy.pin(skill_id, previous_version, reason=reason)
    return policy.pins[skill_id]


def assert_pin_compatible(catalog: SkillCatalog, policy: ProjectSkillPolicy) -> list[str]:
    """Warn when pinned version ≠ loaded catalog version (pinning is advisory until multi-version store)."""
    warnings: list[str] = []
    for sid, pin in policy.pins.items():
        pkg = catalog.get_package(sid)
        if not pkg:
            warnings.append(f"pinned_missing:{sid}")
            continue
        if pin.version and pin.version != pkg.manifest.version:
            warnings.append(f"pin_mismatch:{sid}:want={pin.version}:have={pkg.manifest.version}")
        if pkg.manifest.status == SkillStatus.DEPRECATED:
            warnings.append(f"pinned_deprecated:{sid}")
    return warnings
