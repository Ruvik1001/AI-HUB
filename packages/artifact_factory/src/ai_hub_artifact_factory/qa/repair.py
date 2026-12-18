"""Bounded repair loop — patches typed models, then full re-render + QA."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Callable

from ai_hub_artifact_factory.content_models import DeckDocument, WordDocument
from ai_hub_artifact_factory.qa.schema import ArtifactQAStatus, VisualQAIssue, VisualQAReport


@dataclass
class RepairBudget:
    max_iterations: int = 3
    time_budget_seconds: float = 120.0
    token_budget: int = 50_000
    cost_budget_usd: float = 0.50
    tokens_used: int = 0
    cost_used_usd: float = 0.0

    def exhausted(self, *, started: float, iteration: int) -> str | None:
        if iteration >= self.max_iterations:
            return "iteration_cap"
        if (time.monotonic() - started) >= self.time_budget_seconds:
            return "time_budget"
        if self.tokens_used >= self.token_budget:
            return "token_budget"
        if self.cost_used_usd >= self.cost_budget_usd:
            return "cost_budget"
        return None


def apply_deck_repairs(doc: DeckDocument, issues: list[VisualQAIssue]) -> tuple[DeckDocument, list[dict[str, str]]]:
    """Typed-model repairs — not 'rewrite everything from screenshot'."""
    data = doc.model_dump(mode="json")
    slides = list(data.get("slides") or [])
    fixes: list[dict[str, str]] = []
    codes = {i.code for i in issues}

    # Split dense bullet slides
    new_slides: list[dict[str, Any]] = []
    for s in slides:
        bullets = list(s.get("bullets") or [])
        if len(bullets) > 6 or any(
            i.code == "excessive_text_density" and i.page == (slides.index(s) + 1) for i in issues
        ):
            if len(bullets) > 4:
                mid = max(2, len(bullets) // 2)
                left, right = bullets[:mid], bullets[mid:]
                s = dict(s)
                s["bullets"] = left
                new_slides.append(s)
                clone = dict(s)
                clone["title"] = (s.get("title") or "Continued")[:100] + " (cont.)"
                clone["bullets"] = right
                new_slides.append(clone)
                fixes.append({"fix": "split_dense_slide", "title": str(s.get("title"))})
                continue
        new_slides.append(s)
    slides = new_slides

    # Deduplicate titles
    if "duplicate_titles" in codes:
        seen: set[str] = set()
        for s in slides:
            t = str(s.get("title") or "").strip().lower()
            if t in seen:
                s["title"] = f"{s.get('title')} — detail"
                fixes.append({"fix": "dedupe_title", "title": str(s["title"])})
            seen.add(str(s.get("title") or "").strip().lower())

    # Strip placeholder markers from text fields
    if "placeholder_text" in codes:
        banned = ("lorem ipsum", "TODO", "TBD", "placeholder", "xxx")
        for s in slides:
            for key in ("title", "body", "headline", "quote"):
                val = str(s.get(key) or "")
                low = val.lower()
                if any(b.lower() in low for b in banned):
                    s[key] = "Content pending review"
                    fixes.append({"fix": "strip_placeholder", "field": key})
            if s.get("bullets"):
                cleaned = []
                for b in s["bullets"]:
                    if any(x.lower() in str(b).lower() for x in banned):
                        cleaned.append("Point pending review")
                        fixes.append({"fix": "strip_placeholder_bullet"})
                    else:
                        cleaned.append(b)
                s["bullets"] = cleaned

    # Fill empty titles
    for i, s in enumerate(slides):
        if not str(s.get("title") or "").strip():
            s["title"] = f"Slide {i + 1}"
            fixes.append({"fix": "fill_empty_title", "page": str(i + 1)})

    data["slides"] = slides
    return DeckDocument.model_validate(data), fixes


def apply_word_repairs(doc: WordDocument, issues: list[VisualQAIssue]) -> tuple[WordDocument, list[dict[str, str]]]:
    data = doc.model_dump(mode="json")
    fixes: list[dict[str, str]] = []
    sections = list(data.get("sections") or [])
    for i, sec in enumerate(sections):
        if not str(sec.get("heading") or "").strip():
            sec["heading"] = f"Section {i + 1}"
            fixes.append({"fix": "fill_heading", "page": str(i + 1)})
        paras = [p for p in (sec.get("paragraphs") or []) if str(p).strip()]
        if not paras:
            paras = ["Content to be completed."]
            fixes.append({"fix": "fill_empty_section", "page": str(i + 1)})
        # Strip placeholders
        banned = ("lorem ipsum", "TODO", "TBD", "placeholder")
        new_paras = []
        for p in paras:
            if any(b.lower() in str(p).lower() for b in banned):
                new_paras.append("Content pending review.")
                fixes.append({"fix": "strip_placeholder_para"})
            else:
                new_paras.append(p)
        sec["paragraphs"] = new_paras
    data["sections"] = sections
    return WordDocument.model_validate(data), fixes


@dataclass
class RepairLoopResult:
    model: DeckDocument | WordDocument
    report: VisualQAReport
    iterations: int
    stop_reason: str
    fixes_applied: list[dict[str, str]] = field(default_factory=list)
    office_bytes: bytes = b""


def run_bounded_repair(
    *,
    kind: str,
    model: DeckDocument | WordDocument,
    budget: RepairBudget | None = None,
    evaluate: Callable[[DeckDocument | WordDocument], tuple[bytes, VisualQAReport]],
) -> RepairLoopResult:
    """After each repair: full re-render + QA via ``evaluate``."""
    budget = budget or RepairBudget()
    started = time.monotonic()
    current = model
    all_fixes: list[dict[str, str]] = []
    last_report: VisualQAReport | None = None
    last_bytes = b""
    iteration = 0

    while True:
        reason = budget.exhausted(started=started, iteration=iteration)
        if reason:
            if last_report is None:
                last_bytes, last_report = evaluate(current)
            last_report.statuses.append(ArtifactQAStatus.REPAIR_EXHAUSTED.value)
            last_report.notes.append(f"repair_stop:{reason}")
            last_report.repair_iteration = iteration
            last_report.sample_fixes = all_fixes[:20]
            return RepairLoopResult(
                model=current,
                report=last_report,
                iterations=iteration,
                stop_reason=reason,
                fixes_applied=all_fixes,
                office_bytes=last_bytes,
            )

        last_bytes, last_report = evaluate(current)
        last_report.repair_iteration = iteration
        budget.tokens_used += 500  # accounting for local repair heuristics
        if last_report.passed:
            last_report.sample_fixes = all_fixes[:20]
            return RepairLoopResult(
                model=current,
                report=last_report,
                iterations=iteration,
                stop_reason="passed",
                fixes_applied=all_fixes,
                office_bytes=last_bytes,
            )

        # Apply typed repairs
        if kind == "pptx" and isinstance(current, DeckDocument):
            current, fixes = apply_deck_repairs(current, last_report.issues)
        elif kind in {"docx", "gost_docx"} and isinstance(current, WordDocument):
            current, fixes = apply_word_repairs(current, last_report.issues)
        else:
            last_report.statuses.append(ArtifactQAStatus.REPAIR_EXHAUSTED.value)
            last_report.notes.append("repair_unsupported_kind")
            return RepairLoopResult(
                model=current,
                report=last_report,
                iterations=iteration,
                stop_reason="unsupported",
                fixes_applied=all_fixes,
                office_bytes=last_bytes,
            )

        if not fixes:
            last_report.statuses.append(ArtifactQAStatus.REPAIR_EXHAUSTED.value)
            last_report.notes.append("no_applicable_fixes")
            last_report.sample_fixes = all_fixes[:20]
            return RepairLoopResult(
                model=current,
                report=last_report,
                iterations=iteration,
                stop_reason="no_fixes",
                fixes_applied=all_fixes,
                office_bytes=last_bytes,
            )
        all_fixes.extend(fixes)
        iteration += 1
