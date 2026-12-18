"""Vision-based critique — receives render images + brief + rubric only (no secrets)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol

from ai_hub_artifact_factory.qa.schema import VisualQAIssue

# Compact rubric sent to vision providers (no secrets / raw source dumps).
EVAL_RUBRIC_DECK = """
Presentation rubric:
- One primary thesis per slide; readable font; limited text density.
- Coherent narrative across slides; meaningful charts/diagrams only.
- No random decoration or off-topic imagery; consistent typography.
- Adequate whitespace; clear visual hierarchy.
"""

EVAL_RUBRIC_DOC = """
Document rubric:
- Heading hierarchy; margins/spacing; headers/footers when expected.
- Tables with captions; TOC when requested; no orphan headings or empty pages.
- Readable typography; consistent styles (RU/EN mixed OK when intentional).
"""


class VisionQAProvider(Protocol):
    def critique(
        self,
        *,
        kind: str,
        brief: str,
        page_images: list[bytes],
        rubric: str,
    ) -> list[VisualQAIssue]:
        """Return vision issues. May raise — caller marks qa_skipped."""


@dataclass
class NullVisionProvider:
    """Explicit unavailable provider — never invents a pass."""

    reason: str = "vision_provider_unavailable"

    def critique(self, **_kwargs: Any) -> list[VisualQAIssue]:
        raise RuntimeError(self.reason)


def heuristic_vision_critique(
    *,
    kind: str,
    page_images: list[bytes],
    notes: list[str] | None = None,
) -> list[VisualQAIssue]:
    """Deterministic stand-in when no LLM vision: inspect image byte sizes only.

    Does **not** claim visual_pass alone — used as supplemental signals.
    """
    issues: list[VisualQAIssue] = []
    if not page_images:
        issues.append(
            VisualQAIssue(
                "no_raster_pages",
                "error",
                "No page rasters available for vision QA",
                issue_type="vision",
                suggested_fix="Enable LibreOffice PDF + rasterization",
                confidence=1.0,
            )
        )
        return issues
    for i, img in enumerate(page_images):
        page = i + 1
        if len(img) < 800:
            issues.append(
                VisualQAIssue(
                    "near_empty_page_raster",
                    "warning",
                    f"Page {page} raster unusually small (possible blank)",
                    issue_type="vision",
                    page=page,
                    evidence={"bytes": len(img)},
                    suggested_fix="Check for empty page / failed render",
                    confidence=0.7,
                )
            )
        if len(img) > 8_000_000:
            issues.append(
                VisualQAIssue(
                    "oversized_raster",
                    "info",
                    f"Page {page} raster very large",
                    issue_type="vision",
                    page=page,
                    evidence={"bytes": len(img)},
                    suggested_fix="Downscale preview retention",
                    confidence=0.6,
                )
            )
    # Duplicate page detection by exact bytes
    seen: dict[bytes, int] = {}
    for i, img in enumerate(page_images):
        key = img[:4096] + img[-256:] if len(img) > 4352 else img
        if key in seen:
            issues.append(
                VisualQAIssue(
                    "duplicate_page_raster",
                    "warning",
                    f"Page {i + 1} raster matches page {seen[key]} (repetitive)",
                    issue_type="vision",
                    page=i + 1,
                    suggested_fix="Remove duplicate / repetitive slides",
                    confidence=0.75,
                )
            )
        else:
            seen[key] = i + 1
    if notes:
        _ = notes  # reserved for brief-scoped checks
    _ = kind
    return issues


def build_safe_brief(*, title: str, kind: str, slide_or_section_titles: list[str]) -> str:
    """Minimal brief for vision — titles only, no secrets or full body."""
    lines = [f"Artifact: {title[:120]}", f"Kind: {kind}", "Outline:"]
    for t in slide_or_section_titles[:40]:
        lines.append(f"- {t[:100]}")
    return "\n".join(lines)
