"""Structured visual QA report schema and explicit pass statuses."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class ArtifactQAStatus(str, Enum):
    """Mutually visible outcomes — never imply success without render+QA."""

    STRUCTURAL_PASS = "structural_pass"
    STRUCTURAL_FAIL = "structural_fail"
    VISUAL_PASS = "visual_pass"
    VISUAL_FAIL = "visual_fail"
    VISUAL_CHECK_NOT_PERFORMED = "visual_check_not_performed"
    RENDER_FAILED = "render_failed"
    QA_SKIPPED = "qa_skipped"
    REPAIR_EXHAUSTED = "repair_exhausted"


@dataclass
class VisualQAIssue:
    code: str
    severity: str  # error | warning | info
    message: str
    issue_type: str = "structural"  # structural | geometry | vision | format
    page: int | None = None  # 1-based slide/page
    evidence: dict[str, Any] = field(default_factory=dict)
    suggested_fix: str = ""
    confidence: float = 1.0
    repair_hint: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "severity": self.severity,
            "message": self.message,
            "issue_type": self.issue_type,
            "page": self.page,
            "evidence": self.evidence,
            "suggested_fix": self.suggested_fix or self.repair_hint,
            "confidence": round(self.confidence, 3),
            "repair_hint": self.repair_hint or self.suggested_fix,
        }


@dataclass
class VisualQAReport:
    structural_pass: bool
    visual_pass: bool | None  # None = not run / skipped
    render_ok: bool
    statuses: list[str] = field(default_factory=list)
    score: float = 0.0
    issues: list[VisualQAIssue] = field(default_factory=list)
    page_count: int = 0
    raster_count: int = 0
    pdf_bytes_len: int = 0
    libreoffice_used: bool = False
    vision_used: bool = False
    vision_skipped_reason: str | None = None
    notes: list[str] = field(default_factory=list)
    repair_iteration: int = 0
    before_after_paths: dict[str, str] = field(default_factory=dict)
    sample_fixes: list[dict[str, str]] = field(default_factory=list)

    @property
    def visual_qa_ready(self) -> bool:
        """True only after real LibreOffice (or pinned container) render + visual pass.

        Never true for stub PDF / missing soffice. Releases must not claim
        ``visual_qa=ready`` unless this is True.
        """
        return bool(self.libreoffice_used and self.visual_pass is True and self.render_ok)

    @property
    def visual_check_not_performed(self) -> bool:
        if ArtifactQAStatus.VISUAL_CHECK_NOT_PERFORMED.value in self.statuses:
            return True
        return self.visual_pass is None and not self.libreoffice_used

    @property
    def passed(self) -> bool:
        """Structural OOXML deliverable OK — not a visual_qa=ready claim."""
        return bool(self.structural_pass)

    def to_dict(self) -> dict[str, Any]:
        return {
            "passed": self.passed,
            "structural_pass": self.structural_pass,
            "visual_pass": self.visual_pass,
            "visual_qa_ready": self.visual_qa_ready,
            "visual_check_not_performed": self.visual_check_not_performed,
            "render_ok": self.render_ok,
            "statuses": list(self.statuses),
            "score": round(self.score, 3),
            "issues": [i.to_dict() for i in self.issues],
            "page_count": self.page_count,
            "raster_count": self.raster_count,
            "pdf_bytes_len": self.pdf_bytes_len,
            "libreoffice_used": self.libreoffice_used,
            "vision_used": self.vision_used,
            "vision_skipped_reason": self.vision_skipped_reason,
            "notes": self.notes,
            "repair_iteration": self.repair_iteration,
            "before_after_paths": self.before_after_paths,
            "sample_fixes": self.sample_fixes,
            # backward-compatible aliases
            "pdf_preview_path": "memory:preview.pdf" if self.pdf_bytes_len else None,
            "client_ready": self.visual_qa_ready,
        }


def score_from_issues(issues: list[VisualQAIssue]) -> tuple[bool, float]:
    errors = [i for i in issues if i.severity == "error"]
    warns = [i for i in issues if i.severity == "warning"]
    if errors:
        return False, max(0.0, 0.55 - 0.08 * len(errors))
    return True, max(0.55, 1.0 - 0.04 * len(warns))


def legacy_issue_to_visual(code: str, severity: str, message: str, repair_hint: str = "") -> VisualQAIssue:
    return VisualQAIssue(
        code=code,
        severity=severity,
        message=message,
        issue_type="structural",
        suggested_fix=repair_hint,
        repair_hint=repair_hint,
        confidence=1.0,
    )
