"""Scoring rubric for golden / provider evals (Prompt 08)."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

REQUIRED_ARCHETYPES = (
    "business_proposal",
    "executive_report",
    "technical_architecture_deck",
    "investor_pitch_deck",
    "product_roadmap_deck",
    "research_report",
    "project_status_report",
    "technical_documentation",
)

RUBRIC_DIMENSIONS = (
    "factuality",
    "structure",
    "narrative",
    "readability",
    "design_consistency",
    "rendering",
    "accessibility",
    "editability",
)


@dataclass
class RubricScores:
    factuality: float = 0.0
    structure: float = 0.0
    narrative: float = 0.0
    readability: float = 0.0
    design_consistency: float = 0.0
    rendering: float = 0.0
    accessibility: float = 0.0
    editability: float = 0.0

    def average(self) -> float:
        vals = [getattr(self, d) for d in RUBRIC_DIMENSIONS]
        return sum(vals) / len(vals) if vals else 0.0

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["average"] = round(self.average(), 3)
        return d


def score_from_qa(
    *,
    kind: str,
    qa: dict[str, Any],
    has_editable_ooxml: bool,
) -> RubricScores:
    """Deterministic heuristic scores from QA report (0–1). Not a vision claim."""
    structural = 1.0 if qa.get("structural_pass") else 0.35
    issues = qa.get("issues") or []
    err_n = sum(1 for i in issues if i.get("severity") == "error")
    warn_n = sum(1 for i in issues if i.get("severity") == "warning")
    render = 1.0 if qa.get("libreoffice_used") and qa.get("render_ok") else (
        0.55 if qa.get("visual_check_not_performed") else 0.4
    )
    visual = 1.0 if qa.get("visual_qa_ready") else (0.5 if qa.get("visual_check_not_performed") else 0.3)
    readability = max(0.0, 1.0 - 0.08 * err_n - 0.03 * warn_n)
    design = structural * 0.7 + visual * 0.3
    accessibility = 0.7 if kind in {"docx", "gost_docx"} else 0.65
    if any(i.get("code") == "low_contrast" for i in issues):
        accessibility -= 0.2
    return RubricScores(
        factuality=0.75,  # provenance/fact-bank scored separately in provider eval
        structure=structural,
        narrative=0.7 if kind == "pptx" else 0.65,
        readability=readability,
        design_consistency=design,
        rendering=render,
        accessibility=max(0.0, accessibility),
        editability=1.0 if has_editable_ooxml else 0.0,
    )


def rubric_description() -> dict[str, str]:
    return {
        "factuality": "Claims grounded in brief/fact bank; no invented metrics",
        "structure": "Heading/slide hierarchy and required sections present",
        "narrative": "Coherent story arc; one thesis per slide/section",
        "readability": "Font size, density, overflow, Cyrillic/RTL survival",
        "design_consistency": "Theme, grid, spacing, chart/image alignment",
        "rendering": "OOXML valid; LO PDF when visual_qa_ready",
        "accessibility": "Headings, alt/captions, contrast where measurable",
        "editability": "Native pptx/docx shapes/text still editable",
    }
