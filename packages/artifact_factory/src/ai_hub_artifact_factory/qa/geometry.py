"""Deterministic geometry / density checks from typed model + OOXML (no LLM)."""

from __future__ import annotations

import io
import re
import zipfile
from typing import Any
from xml.etree import ElementTree as ET

from ai_hub_artifact_factory.content_models import DeckDocument, WordDocument
from ai_hub_artifact_factory.qa.schema import VisualQAIssue

NS_A = {"a": "http://schemas.openxmlformats.org/drawingml/2006/main"}
NS_W = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}

# EMU / pt helpers for slide (16:9 default from design_system)
MIN_TITLE_PT = 18
MIN_BODY_PT = 12
MAX_BULLETS = 6
MAX_CHARS_PER_SLIDE = 900
MAX_CHARS_PER_PAGE_SECTION = 4000


def geometry_qa_deck(doc: DeckDocument, pptx_bytes: bytes | None = None) -> list[VisualQAIssue]:
    issues: list[VisualQAIssue] = []
    titles: list[str] = []
    for i, s in enumerate(doc.slides):
        page = i + 1
        titles.append(s.title.strip().lower())
        bullets = list(getattr(s, "bullets", None) or [])
        steps = list(getattr(s, "steps", None) or [])
        items = bullets or steps
        text_blob = " ".join(
            filter(
                None,
                [
                    s.title,
                    getattr(s, "body", None),
                    getattr(s, "headline", None),
                    " ".join(items),
                    getattr(s, "quote", None) or "",
                ],
            )
        )
        if len(items) > MAX_BULLETS:
            issues.append(
                VisualQAIssue(
                    "excessive_text_density",
                    "warning",
                    f"Slide {page}: {len(items)} bullets/steps (max {MAX_BULLETS} for readability)",
                    issue_type="geometry",
                    page=page,
                    evidence={"count": len(items), "max": MAX_BULLETS},
                    suggested_fix="Split into two slides or convert to diagram/timeline",
                    confidence=0.95,
                )
            )
        if len(text_blob) > MAX_CHARS_PER_SLIDE:
            issues.append(
                VisualQAIssue(
                    "slide_text_overflow_risk",
                    "warning",
                    f"Slide {page}: high character density ({len(text_blob)} chars)",
                    issue_type="geometry",
                    page=page,
                    evidence={"chars": len(text_blob), "max": MAX_CHARS_PER_SLIDE},
                    suggested_fix="Reduce copy; one thesis per slide",
                    confidence=0.85,
                )
            )
        # One primary thesis: title + long body + many bullets often overloads
        if getattr(s, "body", None) and len(items) >= 5:
            issues.append(
                VisualQAIssue(
                    "multiple_theses",
                    "warning",
                    f"Slide {page}: body plus many bullets — prefer one thesis",
                    issue_type="geometry",
                    page=page,
                    suggested_fix="Keep either narrative body or short bullet list",
                    confidence=0.8,
                )
            )
        # Low-res / missing image for image layout
        layout = getattr(s.layout, "value", str(s.layout))
        if layout == "image":
            media = getattr(s, "image", None) or getattr(s, "media", None)
            if media is None:
                issues.append(
                    VisualQAIssue(
                        "image_missing",
                        "error",
                        f"Slide {page}: image layout without media ref",
                        issue_type="geometry",
                        page=page,
                        suggested_fix="Attach MediaRef or change layout",
                        confidence=1.0,
                    )
                )

    # Duplicate / near-empty
    if len(titles) != len(set(titles)) and len(titles) > 2:
        issues.append(
            VisualQAIssue(
                "duplicate_titles",
                "warning",
                "Repeated slide titles weaken narrative",
                issue_type="geometry",
                suggested_fix="Unique title per slide",
                confidence=0.9,
            )
        )
    for i, s in enumerate(doc.slides):
        if not (s.title or "").strip():
            issues.append(
                VisualQAIssue(
                    "empty_title",
                    "error",
                    f"Slide {i + 1} empty title",
                    issue_type="geometry",
                    page=i + 1,
                    suggested_fix="Add a clear title",
                    confidence=1.0,
                )
            )
        thin = not (getattr(s, "bullets", None) or getattr(s, "steps", None) or getattr(s, "body", None))
        layout = getattr(s.layout, "value", str(s.layout))
        if thin and layout not in {"title", "section", "closing", "quote"}:
            issues.append(
                VisualQAIssue(
                    "near_empty_slide",
                    "warning",
                    f"Slide {i + 1} near-empty for layout {layout}",
                    issue_type="geometry",
                    page=i + 1,
                    suggested_fix="Add content or remove slide",
                    confidence=0.85,
                )
            )

    if pptx_bytes:
        issues.extend(_font_size_from_pptx(pptx_bytes))
        issues.extend(_overlap_heuristic_from_pptx(pptx_bytes))
    return issues


def geometry_qa_word(doc: WordDocument, docx_bytes: bytes | None = None) -> list[VisualQAIssue]:
    issues: list[VisualQAIssue] = []
    headings = [s.heading.strip() for s in doc.sections if s.heading.strip()]
    if len(headings) != len(set(h.lower() for h in headings)) and len(headings) > 1:
        issues.append(
            VisualQAIssue(
                "duplicate_headings",
                "warning",
                "Duplicate section headings",
                issue_type="geometry",
                suggested_fix="Make headings unique and hierarchical",
                confidence=0.9,
            )
        )
    for i, sec in enumerate(doc.sections):
        page = i + 1
        if not sec.heading.strip():
            issues.append(
                VisualQAIssue(
                    "orphan_heading",
                    "error",
                    f"Section {page} missing heading",
                    issue_type="geometry",
                    page=page,
                    suggested_fix="Add Heading style text",
                    confidence=1.0,
                )
            )
        body = " ".join(sec.paragraphs)
        if len(body) > MAX_CHARS_PER_PAGE_SECTION:
            issues.append(
                VisualQAIssue(
                    "section_too_dense",
                    "warning",
                    f"Section {page} very long ({len(body)} chars) — pagination risk",
                    issue_type="geometry",
                    page=page,
                    evidence={"chars": len(body)},
                    suggested_fix="Split section or use subsections",
                    confidence=0.8,
                )
            )
        if not sec.paragraphs or all(not p.strip() for p in sec.paragraphs):
            issues.append(
                VisualQAIssue(
                    "empty_section",
                    "warning",
                    f"Section {page} has no paragraphs",
                    issue_type="geometry",
                    page=page,
                    suggested_fix="Add content or remove section",
                    confidence=0.9,
                )
            )
    if doc.include_toc and not doc.sections:
        issues.append(
            VisualQAIssue(
                "toc_without_sections",
                "warning",
                "TOC requested but no sections for hierarchy",
                issue_type="geometry",
                suggested_fix="Add headed sections before enabling TOC",
                confidence=0.95,
            )
        )
    if docx_bytes:
        issues.extend(_heading_styles_from_docx(docx_bytes))
    return issues


def _font_size_from_pptx(data: bytes) -> list[VisualQAIssue]:
    """Parse sz attributes (hundredths of a point) from slide XML."""
    issues: list[VisualQAIssue] = []
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            slides = sorted(
                n for n in z.namelist() if n.startswith("ppt/slides/slide") and n.endswith(".xml")
            )
            for idx, name in enumerate(slides):
                xml = z.read(name).decode("utf-8", errors="ignore")
                sizes = [int(m) / 100 for m in re.findall(r'sz="(\d+)"', xml)]
                if not sizes:
                    continue
                tiny = [s for s in sizes if s < MIN_BODY_PT]
                if tiny:
                    issues.append(
                        VisualQAIssue(
                            "too_small_font",
                            "error" if min(tiny) < 10 else "warning",
                            f"Slide {idx + 1}: font size {min(tiny):.1f}pt below readable threshold",
                            issue_type="geometry",
                            page=idx + 1,
                            evidence={"min_pt": min(tiny), "threshold": MIN_BODY_PT},
                            suggested_fix=f"Raise body text to ≥{MIN_BODY_PT}pt, titles ≥{MIN_TITLE_PT}pt",
                            confidence=0.9,
                        )
                    )
    except zipfile.BadZipFile:
        issues.append(
            VisualQAIssue(
                "bad_zip",
                "error",
                "OOXML zip unreadable during geometry QA",
                issue_type="format",
                suggested_fix="Re-render",
                confidence=1.0,
            )
        )
    return issues


def _overlap_heuristic_from_pptx(data: bytes) -> list[VisualQAIssue]:
    """Flag many absolute-positioned shapes with identical off values as overlap risk."""
    issues: list[VisualQAIssue] = []
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            slides = sorted(
                n for n in z.namelist() if n.startswith("ppt/slides/slide") and n.endswith(".xml")
            )
            for idx, name in enumerate(slides):
                xml = z.read(name)
                # Count sp elements; if many share same off x/y → overlap risk
                offs = re.findall(rb'a:off[^>]*x="(\d+)"[^>]*y="(\d+)"', xml)
                if len(offs) >= 4:
                    from collections import Counter

                    c = Counter(offs)
                    dup = [k for k, v in c.items() if v >= 2]
                    if dup:
                        issues.append(
                            VisualQAIssue(
                                "shape_overlap_risk",
                                "warning",
                                f"Slide {idx + 1}: multiple shapes share position (overlap risk)",
                                issue_type="geometry",
                                page=idx + 1,
                                evidence={"shared_positions": len(dup)},
                                suggested_fix="Adjust layout grid / reduce stacked shapes",
                                confidence=0.7,
                            )
                        )
    except zipfile.BadZipFile:
        pass
    return issues


def _heading_styles_from_docx(data: bytes) -> list[VisualQAIssue]:
    issues: list[VisualQAIssue] = []
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            xml = z.read("word/document.xml")
            root = ET.fromstring(xml)
            styles = []
            for p in root.findall(".//w:p", NS_W):
                pstyle = p.find("./w:pPr/w:pStyle", NS_W)
                if pstyle is not None:
                    styles.append(pstyle.get(f"{{{NS_W['w']}}}val") or "")
            heading_styles = [s for s in styles if s.lower().startswith("heading")]
            if not heading_styles and styles:
                # may still use outline — soft warn
                issues.append(
                    VisualQAIssue(
                        "missing_heading_styles",
                        "warning",
                        "No Heading* paragraph styles detected in document.xml",
                        issue_type="geometry",
                        suggested_fix="Use Heading 1/2 styles for hierarchy",
                        confidence=0.75,
                    )
                )
    except (zipfile.BadZipFile, KeyError, ET.ParseError):
        issues.append(
            VisualQAIssue(
                "docx_parse_failed",
                "error",
                "Could not parse DOCX for heading QA",
                issue_type="format",
                suggested_fix="Re-render DOCX",
                confidence=1.0,
            )
        )
    return issues


def contrast_luminance_pair(fg_hex: str, bg_hex: str) -> float | None:
    """WCAG relative luminance contrast ratio; None if parse fails."""
    try:
        def lum(h: str) -> float:
            h = h.lstrip("#")
            r, g, b = int(h[0:2], 16) / 255, int(h[2:4], 16) / 255, int(h[4:6], 16) / 255

            def f(c: float) -> float:
                return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

            R, G, B = f(r), f(g), f(b)
            return 0.2126 * R + 0.7152 * G + 0.0722 * B

        L1, L2 = lum(fg_hex), lum(bg_hex)
        lighter, darker = max(L1, L2), min(L1, L2)
        return (lighter + 0.05) / (darker + 0.05)
    except Exception:  # noqa: BLE001
        return None


def theme_contrast_issues(theme: Any) -> list[VisualQAIssue]:
    issues: list[VisualQAIssue] = []
    fg = getattr(theme, "text", None) or (theme.get("text") if isinstance(theme, dict) else None)
    bg = getattr(theme, "background", None) or (theme.get("background") if isinstance(theme, dict) else None)
    if not fg or not bg:
        return issues
    ratio = contrast_luminance_pair(str(fg), str(bg))
    if ratio is not None and ratio < 4.5:
        issues.append(
            VisualQAIssue(
                "contrast_failure",
                "error",
                f"Text/background contrast {ratio:.2f} < 4.5",
                issue_type="geometry",
                evidence={"ratio": ratio, "fg": fg, "bg": bg},
                suggested_fix="Darken text or lighten background",
                confidence=0.95,
            )
        )
    return issues
