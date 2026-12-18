"""Skill catalog loader — directory packages + legacy flat files."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from ai_hub_skills.manifest import (
    SkillManifest,
    SkillStatus,
    SkillTrustLevel,
    compute_content_hash,
)
from ai_hub_skills.permissions import validate_permissions
from ai_hub_skills.progressive import SkillPackage
from ai_hub_skills.quality_spec import QualitySpec, find_quality_spec
from ai_hub_skills.selection import SelectionResult, select_skills
from ai_hub_skills.trust import (
    assert_no_privilege_escalation,
    quarantine_imported_manifest,
    review_skill_text,
)

SKILLS_DIR = Path(__file__).resolve().parent.parent.parent / "skills_catalog"
FIRST_PARTY_DIR = SKILLS_DIR / "first_party"

# Legacy flat-file ids → curated first_party packages
LEGACY_ALIASES: dict[str, str] = {
    "codebase_nav": "codebase-navigation",
    "coding_craft": "coding-implementation",
    "document_writing": "document-writing",
    "presentation": "presentation-narrative",
    "revision_loop": "revision-loop",
}


# Legacy Skill dataclass alias for older imports
class Skill:
    def __init__(self, id: str, name: str, description: str, body: str):
        self.id = id
        self.name = name
        self.description = description
        self.body = body

    def prompt_block(self) -> str:
        return f"## Skill: {self.name}\n{self.description}\n\n{self.body}"


class SkillCatalog:
    def __init__(self, directory: Path | None = None):
        self.root = directory or SKILLS_DIR
        self._packages: dict[str, SkillPackage] = {}
        self._presets: dict[str, dict[str, Any]] = {}
        self._load_errors: list[str] = []
        self.reload()

    def resolve_id(self, skill_id: str) -> str:
        sid = (skill_id or "").strip()
        return LEGACY_ALIASES.get(sid, sid)

    def reload(self) -> None:
        self._packages.clear()
        self._presets.clear()
        self._load_errors.clear()
        # Built-in micro skills (always present)
        for data, body in _BUILTIN:
            self._register_raw(data, body, path="builtin")
        # first_party/<id>/manifest.yaml + SKILL.md
        fp = self.root / "first_party"
        if fp.is_dir():
            for child in sorted(fp.iterdir()):
                if child.is_dir():
                    self._load_package_dir(child, default_trust=SkillTrustLevel.FIRST_PARTY)
        # team/user overlays (optional)
        for overlay, trust in (
            ("team", SkillTrustLevel.TEAM),
            ("user", SkillTrustLevel.USER),
            ("imported", SkillTrustLevel.IMPORTED),
        ):
            d = self.root / overlay
            if d.is_dir():
                for child in sorted(d.iterdir()):
                    if child.is_dir():
                        self._load_package_dir(child, default_trust=trust)
        # Legacy flat *.md / *.yaml at catalog root (skip presets.yaml)
        if self.root.is_dir():
            for path in sorted(self.root.glob("*.md")) + sorted(self.root.glob("*.yaml")):
                if path.name == "presets.yaml":
                    self._load_presets(path)
                    continue
                self._load_legacy_file(path)

    def _load_presets(self, path: Path) -> None:
        try:
            raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
            presets = raw.get("presets") if isinstance(raw, dict) else None
            if isinstance(presets, dict):
                self._presets = presets
        except Exception as exc:  # noqa: BLE001
            self._load_errors.append(f"{path}: {exc}")

    def _load_package_dir(self, directory: Path, *, default_trust: SkillTrustLevel) -> None:
        man_path = directory / "manifest.yaml"
        skill_path = directory / "SKILL.md"
        if not man_path.exists():
            # allow SKILL.md with YAML frontmatter only
            if skill_path.exists():
                self._load_frontmatter_skill(skill_path, default_trust=default_trust)
            return
        try:
            raw = yaml.safe_load(man_path.read_text(encoding="utf-8")) or {}
            if not isinstance(raw, dict):
                self._load_errors.append(f"{directory}: manifest not a mapping")
                return
            raw.setdefault("trust_level", default_trust.value)
            raw.setdefault("id", directory.name)
            man_text = man_path.read_text(encoding="utf-8")
            body = skill_path.read_text(encoding="utf-8") if skill_path.exists() else ""
            from ai_hub_skills.trust import check_package_size, is_revoked

            size_errs = check_package_size(manifest_yaml=man_text, skill_md=body)
            if size_errs:
                self._load_errors.append(f"{directory}: {size_errs}")
                return
            raw["content_hash"] = compute_content_hash(man_text, body)
            if is_revoked(str(raw.get("id") or directory.name), str(raw.get("version") or "")):
                raw["revoked"] = True
                raw["status"] = "disabled"
            self._register_raw(raw, body, path=str(directory))
        except Exception as exc:  # noqa: BLE001
            self._load_errors.append(f"{directory}: {exc}")

    def _load_frontmatter_skill(self, path: Path, *, default_trust: SkillTrustLevel) -> None:
        text = path.read_text(encoding="utf-8")
        if text.startswith("---"):
            parts = text.split("---", 2)
            if len(parts) >= 3:
                meta = yaml.safe_load(parts[1]) or {}
                body = parts[2].strip()
                if isinstance(meta, dict):
                    meta.setdefault("id", path.parent.name)
                    meta.setdefault("trust_level", default_trust.value)
                    self._register_raw(meta, body, path=str(path))
                    return
        # plain md fallback
        self._load_legacy_file(path)

    def _load_legacy_file(self, path: Path) -> None:
        try:
            # Prefer curated package when alias target already loaded
            alias_target = LEGACY_ALIASES.get(path.stem)
            if alias_target and alias_target in self._packages:
                return
            text = path.read_text(encoding="utf-8")
            if path.suffix == ".yaml":
                data = yaml.safe_load(text) or {}
                if not isinstance(data, dict):
                    return
                body = str(data.get("body") or "")
                data.setdefault("id", path.stem)
                data.setdefault("name", data.get("id"))
                data.setdefault("summary", data.get("description") or "")
                data.setdefault("status", "deprecated" if alias_target else "approved")
                data.setdefault("trust_level", "first_party")
                data.setdefault("source", "legacy_flat")
                self._register_raw(data, body, path=str(path))
                return
            lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
            desc = lines[0].lstrip("# ").strip() if lines else path.stem
            legacy_triggers = _LEGACY_TRIGGERS.get(path.stem, [])
            data = {
                "id": path.stem,
                "name": path.stem.replace("_", " ").title(),
                "summary": desc[:300],
                "version": "0.1.0",
                "category": "legacy",
                "triggers": {"include": legacy_triggers, "exclude": []},
                "status": "deprecated" if alias_target else "approved",
                "trust_level": "first_party",
                "source": "legacy_flat",
            }
            self._register_raw(data, text, path=str(path))
        except Exception as exc:  # noqa: BLE001
            self._load_errors.append(f"{path}: {exc}")

    def _register_raw(self, data: dict[str, Any], body: str, *, path: str) -> None:
        # Normalize triggers
        tr = data.get("triggers")
        if isinstance(tr, list):
            data["triggers"] = {"include": tr, "exclude": []}
        try:
            # permissions validation
            perms = list(data.get("permissions") or ["prompt"])
            perr = validate_permissions(perms)
            if perr:
                self._load_errors.append(f"{data.get('id')}: {perr}")
                return
            manifest = SkillManifest.model_validate(data)
        except Exception as exc:  # noqa: BLE001
            self._load_errors.append(f"{data.get('id')}: invalid manifest: {exc}")
            return

        # Imported skills: quarantine by default; strip permission escalation
        stripped: list[str] = []
        if manifest.trust_level == SkillTrustLevel.IMPORTED or "imported" in path.replace("\\", "/"):
            manifest, stripped = quarantine_imported_manifest(manifest)
            if stripped:
                self._load_errors.append(
                    f"{manifest.id}: imported_permissions_stripped:{stripped}"
                )

        esc = assert_no_privilege_escalation(manifest)
        if esc:
            self._load_errors.append(f"{manifest.id}: {esc}")
            # still load but mark disabled if first_party violation
            if manifest.trust_level == SkillTrustLevel.FIRST_PARTY:
                manifest = manifest.model_copy(update={"status": SkillStatus.DISABLED})
            elif manifest.trust_level == SkillTrustLevel.IMPORTED:
                manifest = manifest.model_copy(update={"status": SkillStatus.QUARANTINED})

        report = review_skill_text(body, manifest)
        if not report.ok and manifest.trust_level != SkillTrustLevel.FIRST_PARTY:
            manifest = manifest.model_copy(update={"status": SkillStatus.QUARANTINED})
        elif not report.ok and manifest.trust_level == SkillTrustLevel.FIRST_PARTY:
            self._load_errors.append(f"{manifest.id}: trust:{report.findings}")
            # keep approved first_party but record errors; block only clear injection
            if any("prompt_injection" in f or "policy_bypass" in f for f in report.findings):
                manifest = manifest.model_copy(update={"status": SkillStatus.DISABLED})

        quality: QualitySpec | None = None
        if path and path not in {"builtin"}:
            try:
                quality = find_quality_spec(Path(path))
            except Exception as exc:  # noqa: BLE001
                self._load_errors.append(f"{manifest.id}: quality_spec:{exc}")

        self._packages[manifest.id] = SkillPackage(
            manifest=manifest, body=body, path=path, quality=quality
        )

    def get(self, skill_id: str) -> Skill | None:
        pkg = self.get_package(skill_id)
        if not pkg:
            return None
        return Skill(pkg.manifest.id, pkg.manifest.name, pkg.manifest.summary, pkg.body)

    def get_package(self, skill_id: str) -> SkillPackage | None:
        return self._packages.get(self.resolve_id(skill_id))

    def packages(self) -> dict[str, SkillPackage]:
        return dict(self._packages)

    def bind(self, skill_ids: list[str]) -> str:
        blocks = []
        seen: set[str] = set()
        for sid in skill_ids:
            resolved = self.resolve_id(sid)
            if resolved in seen:
                continue
            seen.add(resolved)
            pkg = self._packages.get(resolved)
            if not pkg:
                continue
            if pkg.manifest.status in {SkillStatus.APPROVED, SkillStatus.REVIEWED}:
                blocks.append(pkg.prompt_block())
            elif sid:  # explicit pin may still bind draft/deprecated
                blocks.append(pkg.prompt_block())
        return "\n\n".join(blocks)

    def bind_selection(self, result: SelectionResult) -> str:
        return "\n\n".join(p.prompt_block() for p in result.selected)

    def list(self) -> list[Skill]:
        return [self.get(sid) for sid in self._packages if self.get(sid)]  # type: ignore[misc]

    def list_manifests(self, *, include_disabled: bool = False) -> list[SkillManifest]:
        out = []
        for pkg in self._packages.values():
            if not include_disabled and pkg.manifest.status in {
                SkillStatus.DISABLED,
                SkillStatus.DEPRECATED,
                SkillStatus.QUARANTINED,
            }:
                continue
            out.append(pkg.manifest)
        return out

    def suggest(self, text: str, limit: int = 6) -> list[str]:
        """Backward-compatible keyword suggest (no longer hard-capped at 3)."""
        result = select_skills(self._packages, message=text or "", limit=limit)
        return [p.manifest.id for p in result.selected]

    def select(
        self,
        *,
        message: str,
        mode: str = "ask",
        pinned: list[str] | None = None,
        disabled: list[str] | None = None,
        available_tools: set[str] | None = None,
        disable_auto: bool = False,
        limit: int = 6,
        preset: str | None = None,
    ) -> SelectionResult:
        pin = [self.resolve_id(p) for p in (pinned or [])]
        if preset and preset in self._presets:
            extra = self._presets[preset].get("skills") or []
            pin = list(dict.fromkeys(pin + [self.resolve_id(str(x)) for x in extra]))
        return select_skills(
            self._packages,
            message=message,
            mode=mode,
            pinned=pin,
            disabled=[self.resolve_id(d) for d in (disabled or [])],
            available_tools=available_tools,
            disable_auto=disable_auto,
            limit=limit,
        )

    def list_presets(self) -> list[dict[str, Any]]:
        return [
            {"id": k, "name": v.get("name", k), "skills": list(v.get("skills") or [])}
            for k, v in self._presets.items()
        ]

    def summarize(self) -> list[dict]:
        return [m.to_public_dict() for m in self.list_manifests()]

    @property
    def load_errors(self) -> list[str]:
        return list(self._load_errors)


_BUILTIN: list[tuple[dict, str]] = [
    (
        {
            "id": "cost_aware",
            "name": "Cost Aware",
            "summary": "Prefer cheaper model tiers; ask before Boost to strong.",
            "category": "meta",
            "version": "1.0.0",
            "triggers": {"include": ["бюджет", "дешев", "cost", "сэконом"], "exclude": []},
            "intents": ["plan"],
            "risk_level": "read_only",
            "status": "approved",
            "trust_level": "first_party",
        },
        "## Process\n- Default to nano/cheap.\n- Ask before Boost to strong.\n- Prefer fewer tool rounds when quality is not requested.\n",
    ),
    (
        {
            "id": "security_basics",
            "name": "Security Basics",
            "summary": "OWASP-minded defaults; never log secrets.",
            "category": "security",
            "version": "1.0.0",
            "triggers": {"include": ["security", "owasp", "уязвим", "секрет"], "exclude": []},
            "intents": ["secure"],
            "risk_level": "read_only",
            "status": "approved",
            "trust_level": "first_party",
        },
        "## Bar\n- Never log secrets or put them in prompts/tool results.\n- Validate input; prefer least privilege.\n",
    ),
    (
        {
            "id": "dod_checklist",
            "name": "DoD Checklist",
            "summary": "Always end with a Definition of Done checklist.",
            "category": "quality",
            "version": "1.0.0",
            "triggers": {
                "include": ["definition of done", "dod", "критер", "готовности"],
                "exclude": [],
            },
            "intents": ["implement", "review"],
            "risk_level": "read_only",
            "status": "approved",
            "trust_level": "first_party",
        },
        "## Process\nEnd with:\n- [ ] Tests\n- [ ] Docs\n- [ ] No secrets\n- [ ] How to verify\n",
    ),
]

_LEGACY_TRIGGERS: dict[str, list[str]] = {
    "presentation": ["презентац", "презу", "pptx", "слайд", "pitch deck", "slides", "presentation"],
    "document_writing": ["документ", "тз", "readme", "docx", "гост", "спецификац", "отчёт", "отчет"],
    "coding_craft": ["код", "code", "рефактор", "implement", "баг", "bug", "патч"],
    "codebase_nav": ["найди", "где ", "where", "файл", "репо", "repo", "path", "module"],
    "revision_loop": ["доработ", "правк", "исправ", "переделай", "revision", "iterate"],
}


SKILLS_LIST_SPEC = {
    "type": "function",
    "function": {
        "name": "skills_list",
        "description": "List Hub skills (procedures with manifests). Prefer approved first-party skills.",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Optional filter"},
                "category": {"type": "string"},
            },
        },
    },
}

SKILLS_APPLY_SPEC = {
    "type": "function",
    "function": {
        "name": "skills_apply",
        "description": (
            "Apply one or more skills by id — returns progressive skill instructions. "
            "Skills are procedures, not agent personas. Cannot expand permissions."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "skill_ids": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": 'e.g. ["coding-implementation", "incident-triage-5xx"]',
                }
            },
            "required": ["skill_ids"],
        },
    },
}
