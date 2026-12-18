"""Strict typed content contracts — reject unknown fields and oversized text before render."""

from __future__ import annotations

from enum import Enum
from typing import Annotated, Any, Literal, Union

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Citation(StrictModel):
    text: str = Field(max_length=500)
    url: str | None = Field(default=None, max_length=2000)
    accessed_at: str | None = Field(default=None, max_length=40)
    confidence: Literal["high", "medium", "low", "unknown"] = "unknown"


class MediaRef(StrictModel):
    file_id: str | None = Field(default=None, max_length=64)
    url: str | None = Field(default=None, max_length=2000)
    attribution: str | None = Field(default=None, max_length=500)
    license: str | None = Field(default=None, max_length=120)
    alt: str | None = Field(default=None, max_length=300)

    @model_validator(mode="after")
    def _need_source(self) -> MediaRef:
        if not self.file_id and not self.url:
            raise ValueError("media requires file_id or url")
        return self


class ChartSeries(StrictModel):
    name: str = Field(max_length=80)
    values: list[float] = Field(min_length=1, max_length=24)


class ChartSpec(StrictModel):
    chart_type: Literal["bar", "line", "pie"] = "bar"
    categories: list[str] = Field(min_length=1, max_length=24)
    series: list[ChartSeries] = Field(min_length=1, max_length=6)
    title: str | None = Field(default=None, max_length=120)


class SlideLayout(str, Enum):
    TITLE = "title"
    SECTION = "section"
    BULLETS = "bullets"
    STEPS = "steps"
    TWO_COL = "two_col"
    QUOTE = "quote"
    IMAGE = "image"
    CLOSING = "closing"
    CHART = "chart"
    TIMELINE = "timeline"


class SlideBase(StrictModel):
    layout: SlideLayout
    title: str = Field(max_length=120)
    kicker: str | None = Field(default=None, max_length=80)
    headline: str | None = Field(default=None, max_length=160)
    body: str | None = Field(default=None, max_length=800)
    bullets: list[str] = Field(default_factory=list, max_length=8)
    speaker_notes: str | None = Field(default=None, max_length=2000)
    citations: list[Citation] = Field(default_factory=list, max_length=8)
    footnote: str | None = Field(default=None, max_length=240)

    @field_validator("bullets")
    @classmethod
    def _bullet_len(cls, v: list[str]) -> list[str]:
        out = []
        for b in v:
            s = str(b).strip()
            if not s:
                continue
            if len(s) > 200:
                raise ValueError(f"bullet too long ({len(s)}>200)")
            out.append(s)
        return out


class TitleSlide(SlideBase):
    layout: Literal[SlideLayout.TITLE] = SlideLayout.TITLE
    subtitle: str | None = Field(default=None, max_length=200)


class SectionSlide(SlideBase):
    layout: Literal[SlideLayout.SECTION] = SlideLayout.SECTION


class BulletsSlide(SlideBase):
    layout: Literal[SlideLayout.BULLETS] = SlideLayout.BULLETS


class StepsSlide(SlideBase):
    layout: Literal[SlideLayout.STEPS] = SlideLayout.STEPS
    steps: list[str] = Field(default_factory=list, max_length=8)


class TwoColSlide(SlideBase):
    layout: Literal[SlideLayout.TWO_COL] = SlideLayout.TWO_COL
    left_title: str | None = Field(default=None, max_length=80)
    right_title: str | None = Field(default=None, max_length=80)
    left_bullets: list[str] = Field(default_factory=list, max_length=6)
    right_bullets: list[str] = Field(default_factory=list, max_length=6)


class QuoteSlide(SlideBase):
    layout: Literal[SlideLayout.QUOTE] = SlideLayout.QUOTE
    quote: str = Field(max_length=400)
    attribution: str | None = Field(default=None, max_length=120)


class ImageSlide(SlideBase):
    layout: Literal[SlideLayout.IMAGE] = SlideLayout.IMAGE
    image: MediaRef
    image_placement: Literal["side", "hero", "background"] = "side"


class ClosingSlide(SlideBase):
    layout: Literal[SlideLayout.CLOSING] = SlideLayout.CLOSING
    cta: str | None = Field(default=None, max_length=160)


class ChartSlide(SlideBase):
    layout: Literal[SlideLayout.CHART] = SlideLayout.CHART
    chart: ChartSpec


class TimelineSlide(SlideBase):
    layout: Literal[SlideLayout.TIMELINE] = SlideLayout.TIMELINE
    milestones: list[str] = Field(min_length=2, max_length=8)


Slide = Annotated[
    Union[
        TitleSlide,
        SectionSlide,
        BulletsSlide,
        StepsSlide,
        TwoColSlide,
        QuoteSlide,
        ImageSlide,
        ClosingSlide,
        ChartSlide,
        TimelineSlide,
    ],
    Field(discriminator="layout"),
]


class ThemeRef(StrictModel):
    template_id: str = Field(default="neutral_pro", max_length=64)
    primary: str | None = Field(default=None, pattern=r"^#?[0-9A-Fa-f]{6}$")
    accent: str | None = Field(default=None, pattern=r"^#?[0-9A-Fa-f]{6}$")
    background: str | None = Field(default=None, pattern=r"^#?[0-9A-Fa-f]{6}$")
    text: str | None = Field(default=None, pattern=r"^#?[0-9A-Fa-f]{6}$")
    brand: str | None = Field(default=None, max_length=80)
    footer: str | None = Field(default=None, max_length=120)
    logo: MediaRef | None = None


class DeckDocument(StrictModel):
    """Typed presentation content model."""

    title: str = Field(max_length=160)
    narrative: str | None = Field(default=None, max_length=2000)
    audience: str | None = Field(default=None, max_length=200)
    theme: ThemeRef = Field(default_factory=ThemeRef)
    slides: list[Any] = Field(min_length=1, max_length=40)
    fact_bank: list[Citation] = Field(default_factory=list, max_length=40)

    @model_validator(mode="before")
    @classmethod
    def _coerce_slides(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        raw_slides = data.get("slides") or []
        parsed: list[SlideBase] = []
        for i, s in enumerate(raw_slides):
            if not isinstance(s, dict):
                raise ValueError(f"slides[{i}] must be object")
            layout = str(s.get("layout") or "bullets").lower().strip()
            # normalize aliases
            payload = dict(s)
            payload["layout"] = layout
            if "title" not in payload:
                payload["title"] = payload.get("headline") or f"Slide {i + 1}"
            # map legacy fields
            if layout == "steps" and "steps" not in payload and payload.get("bullets"):
                payload["steps"] = payload.get("bullets")
            if layout == "quote" and "quote" not in payload:
                payload["quote"] = payload.get("body") or payload.get("subtitle") or payload["title"]
            if layout == "image":
                if "image" not in payload:
                    payload["image"] = {
                        "file_id": payload.pop("image_file_id", None),
                        "url": payload.pop("image_url", None),
                        "alt": payload.get("title"),
                    }
            try:
                parsed.append(_parse_slide(payload))
            except Exception as exc:  # noqa: BLE001
                raise ValueError(f"slides[{i}] invalid: {exc}") from exc
        data = dict(data)
        data["slides"] = parsed
        return data


def _parse_slide(payload: dict[str, Any]) -> SlideBase:
    layout = str(payload.get("layout") or "bullets")
    mapping: dict[str, type[SlideBase]] = {
        "title": TitleSlide,
        "section": SectionSlide,
        "bullets": BulletsSlide,
        "steps": StepsSlide,
        "two_col": TwoColSlide,
        "quote": QuoteSlide,
        "image": ImageSlide,
        "closing": ClosingSlide,
        "chart": ChartSlide,
        "timeline": TimelineSlide,
    }
    cls = mapping.get(layout)
    if not cls:
        raise ValueError(f"unknown layout: {layout}")
    return cls.model_validate(payload)


class DocProfile(str, Enum):
    BUSINESS_REPORT = "business_report"
    TECHNICAL_SPEC = "technical_spec"
    RUNBOOK = "runbook"
    PROPOSAL = "proposal"
    GOST_ORIENTED = "gost_oriented"  # layout profile — not a compliance claim
    GENERAL = "general"


class DocBlock(StrictModel):
    kind: Literal["heading", "paragraph", "bullets", "table", "image", "page_break", "quote"] = (
        "paragraph"
    )
    level: int = Field(default=1, ge=1, le=3)
    text: str | None = Field(default=None, max_length=4000)
    items: list[str] = Field(default_factory=list, max_length=20)
    rows: list[list[str]] = Field(default_factory=list, max_length=40)
    image: MediaRef | None = None
    caption: str | None = Field(default=None, max_length=240)


class DocSection(StrictModel):
    heading: str = Field(max_length=200)
    paragraphs: list[str] = Field(default_factory=list, max_length=40)
    blocks: list[DocBlock] = Field(default_factory=list, max_length=80)

    @field_validator("paragraphs")
    @classmethod
    def _para_len(cls, v: list[str]) -> list[str]:
        out = []
        for p in v:
            s = str(p).strip()
            if len(s) > 4000:
                raise ValueError("paragraph too long")
            if s:
                out.append(s)
        return out


class WordDocument(StrictModel):
    title: str = Field(max_length=200)
    profile: DocProfile = DocProfile.GENERAL
    subtitle: str | None = Field(default=None, max_length=240)
    meta: dict[str, str] = Field(default_factory=dict)
    sections: list[DocSection] = Field(default_factory=list, max_length=60)
    content: str | None = Field(default=None, max_length=100_000)
    include_toc: bool = False
    citations: list[Citation] = Field(default_factory=list, max_length=40)

    @model_validator(mode="after")
    def _need_body(self) -> WordDocument:
        if not self.sections and not (self.content or "").strip():
            raise ValueError("document needs sections or content")
        # Cap meta keys
        if len(self.meta) > 20:
            raise ValueError("too many meta keys")
        for k, v in self.meta.items():
            if len(k) > 64 or len(v) > 500:
                raise ValueError("meta field too long")
        return self


class ArtifactBrief(StrictModel):
    goal: str = Field(max_length=500)
    audience: str | None = Field(default=None, max_length=200)
    format: Literal["pptx", "docx", "md", "html", "pdf"] = "pptx"
    style: str | None = Field(default=None, max_length=200)
    volume: str | None = Field(default=None, max_length=80)
    brand_url: str | None = Field(default=None, max_length=2000)
    constraints: list[str] = Field(default_factory=list, max_length=20)
    profile: DocProfile | None = None
