"""Extract artifact brief from free-form user/tool payloads (rules, not LLM)."""

from __future__ import annotations

import re

from ai_hub_artifact_factory.content_models import ArtifactBrief, DocProfile


def extract_brief(
    message: str,
    *,
    format_hint: str | None = None,
    brand_url: str | None = None,
) -> ArtifactBrief:
    low = (message or "").lower()
    fmt = (format_hint or "").lower().strip()
    if not fmt:
        if any(k in low for k in ("pptx", "презентац", "слайд", "pitch", "deck")):
            fmt = "pptx"
        elif any(k in low for k in ("docx", "word", "гост", "тз", "runbook", "отчёт", "отчет")):
            fmt = "docx"
        elif "html" in low:
            fmt = "html"
        else:
            fmt = "md"

    profile = None
    if any(k in low for k in ("гост", "gost")):
        profile = DocProfile.GOST_ORIENTED
    elif "runbook" in low:
        profile = DocProfile.RUNBOOK
    elif any(k in low for k in ("proposal", "коммерческ", "pitch")):
        profile = DocProfile.PROPOSAL
    elif any(k in low for k in ("spec", "api", "тз", "architecture")):
        profile = DocProfile.TECHNICAL_SPEC
    elif any(k in low for k in ("report", "отчёт", "отчет", "quarterly")):
        profile = DocProfile.BUSINESS_REPORT

    url = brand_url
    if not url:
        m = re.search(r"https?://[^\s)>\"]+", message or "")
        if m:
            url = m.group(0)

    constraints: list[str] = []
    if "без выдуман" in low or "no invent" in low or "don't invent" in low:
        constraints.append("no_invented_metrics")
    if "источник" in low or "citation" in low:
        constraints.append("require_citations")

    return ArtifactBrief(
        goal=(message or "")[:500] or "Create deliverable",
        format=fmt if fmt in {"pptx", "docx", "md", "html", "pdf"} else "md",  # type: ignore[arg-type]
        brand_url=url,
        profile=profile,
        constraints=constraints,
        volume="standard",
    )
