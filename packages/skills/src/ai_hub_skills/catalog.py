from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml

SKILLS_DIR = Path(__file__).resolve().parent.parent.parent / "skills_catalog"


@dataclass
class Skill:
    id: str
    name: str
    description: str
    body: str

    def prompt_block(self) -> str:
        return f"## Skill: {self.name}\n{self.description}\n\n{self.body}"


class SkillCatalog:
    def __init__(self, directory: Path | None = None):
        self._skills: dict[str, Skill] = {}
        # minimal built-ins
        for sid, name, desc, body in [
            ("dod_checklist", "DoD Checklist", "Always end with DoD", "- [ ] Tests\n- [ ] Docs\n- [ ] No secrets"),
            ("cost_aware", "Cost Aware", "Prefer cheaper tiers", "Ask before Boost to strong."),
            ("security_basics", "Security Basics", "OWASP-minded", "Never log secrets; validate input."),
        ]:
            self._skills[sid] = Skill(sid, name, desc, body)
        d = directory or SKILLS_DIR
        if d.exists():
            for path in list(d.glob("*.md")) + list(d.glob("*.yaml")):
                text = path.read_text(encoding="utf-8")
                if path.suffix == ".yaml":
                    data = yaml.safe_load(text) or {}
                    sid = data.get("id") or path.stem
                    self._skills[sid] = Skill(
                        sid, data.get("name", sid), data.get("description", ""), data.get("body", "")
                    )
                else:
                    self._skills[path.stem] = Skill(path.stem, path.stem, path.stem, text)

    def get(self, skill_id: str) -> Skill | None:
        return self._skills.get(skill_id)

    def bind(self, skill_ids: list[str]) -> str:
        blocks = []
        for sid in skill_ids:
            s = self.get(sid)
            if s:
                blocks.append(s.prompt_block())
        return "\n\n".join(blocks)

    def list(self) -> list[Skill]:
        return list(self._skills.values())
