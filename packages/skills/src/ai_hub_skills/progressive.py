"""Progressive disclosure — inject only needed skill sections under token budget."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING

from ai_hub_skills.manifest import SkillManifest, SkillStatus

if TYPE_CHECKING:
    from ai_hub_skills.quality_spec import QualitySpec


@dataclass
class SkillPackage:
    manifest: SkillManifest
    body: str
    path: str = ""
    quality: QualitySpec | None = None

    def prompt_block(self, *, max_tokens: int | None = None) -> str:
        # Quarantined / disabled skills must not inject into prompts unless explicitly forced
        if self.manifest.status in {SkillStatus.QUARANTINED, SkillStatus.DISABLED}:
            return (
                f"## Skill: {self.manifest.name} (`{self.manifest.id}`) — QUARANTINED\n"
                "Imported/untrusted skill is quarantined. Not applied as instructions.\n"
            )
        budget = max_tokens or self.manifest.context_budget_tokens
        body = select_sections(
            self.body,
            priority=self.manifest.priority_sections,
            max_chars=budget * 4,  # rough chars≈tokens*4
        )
        header = (
            f"## Skill: {self.manifest.name} (`{self.manifest.id}` v{self.manifest.version})\n"
            f"{self.manifest.summary}\n"
        )
        return f"{header}\n{body}".strip()


def select_sections(body: str, *, priority: list[str], max_chars: int) -> str:
    """Keep heading sections; prefer priority titles; truncate to budget."""
    text = (body or "").strip()
    if len(text) <= max_chars:
        return text

    parts = re.split(r"(?m)^(##\s+.+)$", text)
    # parts: [pre, h1, body1, h2, body2, ...]
    if len(parts) <= 1:
        return text[: max_chars - 1] + "…"

    pre = parts[0].strip()
    sections: list[tuple[str, str]] = []
    i = 1
    while i + 1 < len(parts):
        title = parts[i].strip()
        content = parts[i + 1].strip()
        sections.append((title, content))
        i += 2

    def score(title: str) -> int:
        low = title.lower()
        for idx, pref in enumerate(priority or []):
            if pref.lower() in low:
                return 100 - idx
        # Always keep Process / Forbidden / Bar early
        for idx, key in enumerate(("process", "bar", "forbidden", "dod", "qa")):
            if key in low:
                return 80 - idx
        return 0

    sections.sort(key=lambda t: score(t[0]), reverse=True)
    out = [pre] if pre else []
    used = len(pre)
    for title, content in sections:
        chunk = f"{title}\n{content}"
        if used + len(chunk) + 2 > max_chars:
            remain = max_chars - used - len(title) - 5
            if remain > 80:
                out.append(f"{title}\n{content[:remain]}…")
            break
        out.append(chunk)
        used += len(chunk) + 2
    return "\n\n".join(out).strip()
