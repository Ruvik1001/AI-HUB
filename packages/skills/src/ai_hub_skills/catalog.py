from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml

SKILLS_DIR = Path(__file__).resolve().parent.parent.parent / "skills_catalog"

# message keywords → skill ids (auto-apply when relevant)
SKILL_TRIGGERS: list[tuple[str, tuple[str, ...]]] = [
    ("presentation", ("презентац", "презу", "pptx", "слайд", "pitch deck", "slides", "presentation", "астра", "astra")),
    ("document_writing", ("документ", "документац", "тз", "readme", "docx", "гост", "спецификац", "отчёт", "отчет", "напиши файл", "markdown", "инструкц", "руководств")),
    ("coding_craft", ("код", "code", "рефактор", "implement", "функци", "баг", "bug", "pr ", "патч", "typescript", "python")),
    (
        "codebase_nav",
        (
            "найди",
            "где ",
            "where",
            "файл",
            "file",
            "репо",
            "repo",
            "репа",
            "код",
            "code",
            "implement",
            "баг",
            "bug",
            "path",
            "module",
            "класс",
            "функци",
        ),
    ),
    ("revision_loop", ("доработ", "правк", "исправ", "переделай", "обнови файл", "revision", "iterate", "говно", "переделай презу")),
    ("dod_checklist", ("definition of done", "dod", "критер", "готовности")),
    ("security_basics", ("security", "owasp", "уязвим", "секрет")),
    ("cost_aware", ("бюджет", "дешев", "cost", "сэконом")),
]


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
                    # first heading / first line as description
                    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
                    desc = lines[0].lstrip("# ").strip() if lines else path.stem
                    self._skills[path.stem] = Skill(path.stem, path.stem, desc, text)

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

    def suggest(self, text: str, limit: int = 3) -> list[str]:
        low = (text or "").lower()
        hits: list[str] = []
        for sid, keys in SKILL_TRIGGERS:
            if sid not in self._skills:
                continue
            if any(k in low for k in keys):
                hits.append(sid)
            if len(hits) >= limit:
                break
        return hits

    def summarize(self) -> list[dict]:
        return [
            {"id": s.id, "name": s.name, "description": s.description[:200]}
            for s in self._skills.values()
        ]


SKILLS_LIST_SPEC = {
    "type": "function",
    "function": {
        "name": "skills_list",
        "description": "List available Hub skills (playbooks). Call when choosing how to work.",
        "parameters": {"type": "object", "properties": {}},
    },
}

SKILLS_APPLY_SPEC = {
    "type": "function",
    "function": {
        "name": "skills_apply",
        "description": (
            "Apply one or more skills by id — returns full skill instructions to follow now. "
            "Use when a playbook fits (presentation, document_writing, revision_loop, …)."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "skill_ids": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "e.g. [\"presentation\", \"revision_loop\"]",
                }
            },
            "required": ["skill_ids"],
        },
    },
}
