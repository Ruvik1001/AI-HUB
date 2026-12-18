"""Theme templates, typography scale, grids — not a single hardcoded company pack."""

from __future__ import annotations

from dataclasses import dataclass

from ai_hub_artifact_factory.content_models import ThemeRef


@dataclass(frozen=True)
class ThemeTemplate:
    id: str
    name: str
    primary: str
    accent: str
    background: str
    text: str
    muted: str
    card: str
    font_title: str = "Calibri"
    font_body: str = "Calibri"
    # EMUs: 914400 per inch; 16:9 slide 13.333" x 7.5"
    margin_emu: int = 457200  # 0.5"
    gutter_emu: int = 228600  # 0.25"
    title_pt: int = 32
    body_pt: int = 16
    min_font_pt: int = 12


TEMPLATES: dict[str, ThemeTemplate] = {
    "neutral_pro": ThemeTemplate(
        id="neutral_pro",
        name="Neutral professional",
        primary="1F2937",
        accent="2563EB",
        background="FFFFFF",
        text="111827",
        muted="6B7280",
        card="F3F4F6",
    ),
    "slate_dark": ThemeTemplate(
        id="slate_dark",
        name="Slate dark",
        primary="0F172A",
        accent="38BDF8",
        background="0B1220",
        text="E2E8F0",
        muted="94A3B8",
        card="1E293B",
    ),
    "paper_light": ThemeTemplate(
        id="paper_light",
        name="Paper light",
        primary="3F3A34",
        accent="B45309",
        background="FAF7F2",
        text="1C1917",
        muted="78716C",
        card="F5F0E8",
    ),
    "teal_ops": ThemeTemplate(
        id="teal_ops",
        name="Teal operations",
        primary="134E4A",
        accent="0D9488",
        background="FFFFFF",
        text="042F2E",
        muted="5EEAD4",
        card="F0FDFA",
    ),
}


def resolve_theme(ref: ThemeRef | None) -> ThemeTemplate:
    base = TEMPLATES.get((ref.template_id if ref else None) or "neutral_pro", TEMPLATES["neutral_pro"])
    if not ref:
        return base

    def hex6(v: str | None, fallback: str) -> str:
        if not v:
            return fallback
        raw = v.lstrip("#").upper()
        return raw if len(raw) == 6 else fallback

    return ThemeTemplate(
        id=base.id,
        name=base.name,
        primary=hex6(ref.primary, base.primary),
        accent=hex6(ref.accent, base.accent),
        background=hex6(ref.background, base.background),
        text=hex6(ref.text, base.text),
        muted=base.muted,
        card=base.card,
        font_title=base.font_title,
        font_body=base.font_body,
        margin_emu=base.margin_emu,
        gutter_emu=base.gutter_emu,
        title_pt=base.title_pt,
        body_pt=base.body_pt,
        min_font_pt=base.min_font_pt,
    )


def list_templates() -> list[dict[str, str]]:
    return [{"id": t.id, "name": t.name} for t in TEMPLATES.values()]
