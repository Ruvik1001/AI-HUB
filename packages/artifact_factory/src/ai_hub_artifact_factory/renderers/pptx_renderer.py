"""PPTX renderer via python-pptx — grid, typography, layout variation."""

from __future__ import annotations

import io
from typing import Any, Callable

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN
from pptx.util import Emu, Inches, Pt

from ai_hub_artifact_factory.content_models import (
    ChartSlide,
    ClosingSlide,
    DeckDocument,
    ImageSlide,
    QuoteSlide,
    SectionSlide,
    StepsSlide,
    TimelineSlide,
    TitleSlide,
    TwoColSlide,
)
from ai_hub_artifact_factory.design_system import ThemeTemplate, resolve_theme

SLIDE_W = Inches(13.333)
SLIDE_H = Inches(7.5)

LoadImage = Callable[[str | None, str | None], bytes | None]


def render_pptx(
    doc: DeckDocument,
    *,
    load_image: LoadImage | None = None,
) -> bytes:
    theme = resolve_theme(doc.theme)
    prs = Presentation()
    prs.slide_width = SLIDE_W
    prs.slide_height = SLIDE_H
    blank = prs.slide_layouts[6]  # blank

    for slide_model in doc.slides:
        slide = prs.slides.add_slide(blank)
        _paint_bg(slide, theme)
        layout = getattr(slide_model, "layout", None)
        name = layout.value if hasattr(layout, "value") else str(layout)
        if isinstance(slide_model, TitleSlide) or name == "title":
            _render_title(slide, slide_model, theme, doc)
        elif isinstance(slide_model, SectionSlide) or name == "section":
            _render_section(slide, slide_model, theme)
        elif isinstance(slide_model, QuoteSlide) or name == "quote":
            _render_quote(slide, slide_model, theme)
        elif isinstance(slide_model, TwoColSlide) or name == "two_col":
            _render_two_col(slide, slide_model, theme)
        elif isinstance(slide_model, StepsSlide) or name == "steps":
            _render_steps(slide, slide_model, theme)
        elif isinstance(slide_model, ImageSlide) or name == "image":
            _render_image(slide, slide_model, theme, load_image)
        elif isinstance(slide_model, ClosingSlide) or name == "closing":
            _render_closing(slide, slide_model, theme)
        elif isinstance(slide_model, ChartSlide) or name == "chart":
            _render_chart(slide, slide_model, theme)
        elif isinstance(slide_model, TimelineSlide) or name == "timeline":
            _render_timeline(slide, slide_model, theme)
        else:
            _render_bullets(slide, slide_model, theme)
        _footer(slide, theme, doc.theme.footer or doc.theme.brand)
        notes = getattr(slide_model, "speaker_notes", None)
        if notes:
            slide.notes_slide.notes_text_frame.text = notes

    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue()


def _rgb(hex6: str) -> RGBColor:
    h = hex6.lstrip("#")
    return RGBColor(int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def _paint_bg(slide, theme: ThemeTemplate) -> None:
    fill = slide.shapes.add_shape(
        1,  # rect
        Emu(0),
        Emu(0),
        SLIDE_W,
        SLIDE_H,
    )
    fill.fill.solid()
    fill.fill.fore_color.rgb = _rgb(theme.background)
    fill.line.fill.background()
    # send to back
    spTree = slide.shapes._spTree
    sp = fill._element
    spTree.remove(sp)
    spTree.insert(2, sp)


def _textbox(slide, left, top, width, height, text: str, *, size: int, bold: bool, color: str, align=PP_ALIGN.LEFT):
    box = slide.shapes.add_textbox(left, top, width, height)
    tf = box.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = text or ""
    p.alignment = align
    run = p.runs[0] if p.runs else p.add_run()
    if not p.runs:
        run.text = text or ""
    else:
        p.runs[0].text = text or ""
    font = p.runs[0].font
    font.size = Pt(size)
    font.bold = bold
    font.color.rgb = _rgb(color)
    return box


def _bullets_box(slide, left, top, width, height, items: list[str], *, size: int, color: str) -> None:
    box = slide.shapes.add_textbox(left, top, width, height)
    tf = box.text_frame
    tf.word_wrap = True
    for i, item in enumerate(items):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.text = item
        p.level = 0
        p.font.size = Pt(size)
        p.font.color.rgb = _rgb(color)
        p.space_after = Pt(8)


def _render_title(slide, m: Any, theme: ThemeTemplate, doc: DeckDocument) -> None:
    mgn = theme.margin_emu
    _textbox(
        slide,
        Emu(mgn),
        Inches(2.2),
        SLIDE_W - Emu(2 * mgn),
        Inches(1.4),
        m.title,
        size=40,
        bold=True,
        color=theme.text,
        align=PP_ALIGN.CENTER,
    )
    sub = getattr(m, "subtitle", None) or m.headline or doc.audience or ""
    if sub:
        _textbox(
            slide,
            Emu(mgn),
            Inches(3.8),
            SLIDE_W - Emu(2 * mgn),
            Inches(1),
            sub,
            size=20,
            bold=False,
            color=theme.muted,
            align=PP_ALIGN.CENTER,
        )


def _render_section(slide, m: Any, theme: ThemeTemplate) -> None:
    mgn = theme.margin_emu
    if m.kicker:
        _textbox(slide, Emu(mgn), Inches(2.4), SLIDE_W - Emu(2 * mgn), Inches(0.4), m.kicker, size=14, bold=True, color=theme.accent)
    _textbox(
        slide,
        Emu(mgn),
        Inches(3.0),
        SLIDE_W - Emu(2 * mgn),
        Inches(1.2),
        m.title,
        size=36,
        bold=True,
        color=theme.text,
        align=PP_ALIGN.CENTER,
    )


def _render_bullets(slide, m: Any, theme: ThemeTemplate) -> None:
    mgn = theme.margin_emu
    _textbox(slide, Emu(mgn), Emu(mgn), SLIDE_W - Emu(2 * mgn), Inches(1), m.title, size=theme.title_pt, bold=True, color=theme.text)
    items = list(getattr(m, "bullets", None) or [])
    if m.body and not items:
        items = [m.body]
    _bullets_box(slide, Emu(mgn), Inches(1.6), SLIDE_W - Emu(2 * mgn), Inches(5), items[:8], size=theme.body_pt, color=theme.text)


def _render_steps(slide, m: Any, theme: ThemeTemplate) -> None:
    mgn = theme.margin_emu
    _textbox(slide, Emu(mgn), Emu(mgn), SLIDE_W - Emu(2 * mgn), Inches(1), m.title, size=theme.title_pt, bold=True, color=theme.text)
    steps = list(getattr(m, "steps", None) or getattr(m, "bullets", None) or [])
    numbered = [f"{i + 1}. {s}" for i, s in enumerate(steps[:8])]
    _bullets_box(slide, Emu(mgn), Inches(1.6), SLIDE_W - Emu(2 * mgn), Inches(5), numbered, size=theme.body_pt, color=theme.text)


def _render_two_col(slide, m: Any, theme: ThemeTemplate) -> None:
    mgn = theme.margin_emu
    _textbox(slide, Emu(mgn), Emu(mgn), SLIDE_W - Emu(2 * mgn), Inches(0.9), m.title, size=theme.title_pt, bold=True, color=theme.text)
    mid = SLIDE_W / 2
    gap = theme.gutter_emu
    left_items = list(getattr(m, "left_bullets", None) or m.bullets[:4] or [])
    right_items = list(getattr(m, "right_bullets", None) or m.bullets[4:8] or [])
    lt = getattr(m, "left_title", None) or " "
    rt = getattr(m, "right_title", None) or " "
    _textbox(slide, Emu(mgn), Inches(1.4), mid - Emu(mgn + gap), Inches(0.4), lt, size=16, bold=True, color=theme.accent)
    _textbox(slide, mid + Emu(gap), Inches(1.4), mid - Emu(mgn + gap), Inches(0.4), rt, size=16, bold=True, color=theme.accent)
    _bullets_box(slide, Emu(mgn), Inches(2.0), mid - Emu(mgn + gap), Inches(4.5), left_items, size=14, color=theme.text)
    _bullets_box(slide, mid + Emu(gap), Inches(2.0), mid - Emu(mgn + gap), Inches(4.5), right_items, size=14, color=theme.text)


def _render_quote(slide, m: Any, theme: ThemeTemplate) -> None:
    mgn = theme.margin_emu
    quote = getattr(m, "quote", None) or m.body or m.title
    _textbox(
        slide,
        Emu(mgn * 2),
        Inches(2.2),
        SLIDE_W - Emu(4 * mgn),
        Inches(2.5),
        f"“{quote}”",
        size=28,
        bold=False,
        color=theme.text,
        align=PP_ALIGN.CENTER,
    )
    attr = getattr(m, "attribution", None)
    if attr:
        _textbox(
            slide,
            Emu(mgn * 2),
            Inches(5.0),
            SLIDE_W - Emu(4 * mgn),
            Inches(0.5),
            f"— {attr}",
            size=16,
            bold=False,
            color=theme.muted,
            align=PP_ALIGN.CENTER,
        )


def _render_image(slide, m: Any, theme: ThemeTemplate, load_image: LoadImage | None) -> None:
    mgn = theme.margin_emu
    _textbox(slide, Emu(mgn), Emu(mgn), SLIDE_W - Emu(2 * mgn), Inches(0.9), m.title, size=theme.title_pt, bold=True, color=theme.text)
    img = getattr(m, "image", None)
    data = None
    if load_image and img:
        data = load_image(img.file_id, img.url)
    if data:
        stream = io.BytesIO(data)
        placement = getattr(m, "image_placement", "side")
        if placement == "hero":
            slide.shapes.add_picture(stream, Emu(mgn), Inches(1.5), width=SLIDE_W - Emu(2 * mgn), height=Inches(5))
        else:
            slide.shapes.add_picture(stream, Inches(7.2), Inches(1.5), width=Inches(5.5), height=Inches(5))
            items = list(m.bullets or [])
            if m.body:
                items = [m.body] + items
            _bullets_box(slide, Emu(mgn), Inches(1.5), Inches(6), Inches(5), items[:6], size=14, color=theme.text)
    else:
        _textbox(slide, Emu(mgn), Inches(3), SLIDE_W - Emu(2 * mgn), Inches(1), "[image unavailable — check media ref]", size=14, bold=False, color=theme.muted)


def _render_closing(slide, m: Any, theme: ThemeTemplate) -> None:
    mgn = theme.margin_emu
    _textbox(slide, Emu(mgn), Inches(2.5), SLIDE_W - Emu(2 * mgn), Inches(1.2), m.title, size=36, bold=True, color=theme.text, align=PP_ALIGN.CENTER)
    cta = getattr(m, "cta", None) or m.headline or m.body
    if cta:
        _textbox(slide, Emu(mgn), Inches(4.0), SLIDE_W - Emu(2 * mgn), Inches(1), cta, size=18, bold=False, color=theme.accent, align=PP_ALIGN.CENTER)


def _render_chart(slide, m: Any, theme: ThemeTemplate) -> None:
    from pptx.chart.data import CategoryChartData
    from pptx.enum.chart import XL_CHART_TYPE

    mgn = theme.margin_emu
    _textbox(slide, Emu(mgn), Emu(mgn), SLIDE_W - Emu(2 * mgn), Inches(0.9), m.title, size=theme.title_pt, bold=True, color=theme.text)
    chart = m.chart
    data = CategoryChartData()
    data.categories = chart.categories
    for series in chart.series:
        data.add_series(series.name, series.values)
    ctype = {
        "bar": XL_CHART_TYPE.COLUMN_CLUSTERED,
        "line": XL_CHART_TYPE.LINE,
        "pie": XL_CHART_TYPE.PIE,
    }.get(chart.chart_type, XL_CHART_TYPE.COLUMN_CLUSTERED)
    slide.shapes.add_chart(ctype, Emu(mgn), Inches(1.5), SLIDE_W - Emu(2 * mgn), Inches(5), data)


def _render_timeline(slide, m: Any, theme: ThemeTemplate) -> None:
    mgn = theme.margin_emu
    _textbox(slide, Emu(mgn), Emu(mgn), SLIDE_W - Emu(2 * mgn), Inches(0.9), m.title, size=theme.title_pt, bold=True, color=theme.text)
    milestones = list(getattr(m, "milestones", None) or m.bullets or [])
    numbered = [f"→ {s}" for s in milestones[:8]]
    _bullets_box(slide, Emu(mgn), Inches(1.8), SLIDE_W - Emu(2 * mgn), Inches(5), numbered, size=theme.body_pt, color=theme.text)


def _footer(slide, theme: ThemeTemplate, text: str | None) -> None:
    if not text:
        return
    _textbox(
        slide,
        Emu(theme.margin_emu),
        SLIDE_H - Inches(0.45),
        SLIDE_W - Emu(2 * theme.margin_emu),
        Inches(0.35),
        text[:120],
        size=10,
        bold=False,
        color=theme.muted,
    )
