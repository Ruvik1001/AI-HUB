"""Golden eval runner — structural checks in CI; LibreOffice optional."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from ai_hub_artifact_factory.factory import ArtifactFactory
from ai_hub_artifact_factory.rubric import REQUIRED_ARCHETYPES

GOLDEN_DIR = Path(__file__).resolve().parent.parent.parent / "evals" / "golden"


@dataclass
class GoldenResult:
    case_id: str
    kind: str
    passed: bool
    detail: str = ""
    qa_score: float | None = None


@dataclass
class GoldenReport:
    results: list[GoldenResult] = field(default_factory=list)

    @property
    def passed(self) -> int:
        return sum(1 for r in self.results if r.passed)

    @property
    def failed(self) -> int:
        return sum(1 for r in self.results if not r.passed)

    def to_regression_dict(self) -> dict[str, Any]:
        return {
            "passed": self.passed,
            "failed": self.failed,
            "cases": [
                {
                    "id": r.case_id,
                    "kind": r.kind,
                    "passed": r.passed,
                    "detail": r.detail,
                    "qa_score": r.qa_score,
                }
                for r in self.results
            ],
        }


def _load_cases(kind: str) -> list[dict[str, Any]]:
    path = GOLDEN_DIR / kind / "cases.yaml"
    if not path.exists():
        return []
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return list(raw.get("cases") or [])


def run_golden_pptx(factory: ArtifactFactory | None = None) -> GoldenReport:
    fac = factory or ArtifactFactory()
    report = GoldenReport()
    for case in _load_cases("pptx"):
        cid = str(case.get("id") or "case")
        constraints = case.get("constraints") or {}
        built = fac.create(
            format="pptx",
            title=str(case.get("title") or cid),
            slides=list(case.get("slides") or []),
            theme={"template_id": "neutral_pro"},
        )
        ok = bool(built.get("ok"))
        detail = ""
        if not ok:
            detail = str(built.get("error") or built.get("details"))
            report.results.append(GoldenResult(cid, "pptx", False, detail))
            continue
        qa = built.get("qa") or {}
        slides = case.get("slides") or []
        if len(slides) < int(constraints.get("min_slides") or 1):
            ok = False
            detail = "min_slides"
        req = constraints.get("require_layouts") or []
        have = {str(s.get("layout")) for s in slides}
        if any(r not in have for r in req):
            ok = False
            detail = f"missing_layouts:{req}"
        if constraints.get("forbid_placeholders"):
            codes = [i.get("code") for i in qa.get("issues") or []]
            if "placeholder_text" in codes:
                ok = False
                detail = "placeholder"
        if not qa.get("structural_pass", False) and any(
            i.get("severity") == "error" for i in (qa.get("issues") or [])
        ):
            ok = False
            detail = detail or "qa_errors"
        # Must produce openable OOXML
        if not (built.get("bytes") or b"").startswith(b"PK"):
            ok = False
            detail = "not_zip"
        # Visual statuses must be visible (never silent skip / silent ready)
        if not (qa.get("statuses") or qa.get("notes")):
            ok = False
            detail = detail or "missing_qa_statuses"
        if qa.get("visual_qa_ready") and qa.get("visual_check_not_performed"):
            ok = False
            detail = "contradictory_visual_flags"
        if not qa.get("libreoffice_used") and not qa.get("visual_check_not_performed"):
            ok = False
            detail = detail or "missing_visual_check_not_performed"
        report.results.append(
            GoldenResult(cid, "pptx", ok, detail, qa.get("score"))
        )
    return report


def run_golden_docx(factory: ArtifactFactory | None = None) -> GoldenReport:
    fac = factory or ArtifactFactory()
    report = GoldenReport()
    for case in _load_cases("docx"):
        cid = str(case.get("id") or "case")
        constraints = case.get("constraints") or {}
        fmt = "gost_docx" if case.get("profile") == "gost_oriented" else "docx"
        built = fac.create(
            format=fmt,
            title=str(case.get("title") or cid),
            sections=list(case.get("sections") or []),
            meta=dict(case.get("meta") or {}),
            profile=str(case.get("profile") or "general"),
        )
        ok = bool(built.get("ok"))
        detail = ""
        if not ok:
            report.results.append(
                GoldenResult(cid, "docx", False, str(built.get("error") or built.get("details")))
            )
            continue
        sections = case.get("sections") or []
        if len(sections) < int(constraints.get("min_sections") or 1):
            ok = False
            detail = "min_sections"
        if constraints.get("gost_compliance_claimed") is False:
            if built.get("gost_compliance_claimed"):
                ok = False
                detail = "false_gost_claim"
        if not (built.get("bytes") or b"").startswith(b"PK"):
            ok = False
            detail = "not_zip"
        qa = built.get("qa") or {}
        report.results.append(GoldenResult(cid, "docx", ok, detail, qa.get("score")))
    return report


def listed_archetypes() -> set[str]:
    found: set[str] = set()
    for kind in ("pptx", "docx"):
        for case in _load_cases(kind):
            arch = case.get("archetype") or case.get("id")
            if arch:
                found.add(str(arch))
    return found


def required_archetypes_covered() -> tuple[bool, list[str]]:
    have = listed_archetypes()
    missing = [a for a in REQUIRED_ARCHETYPES if a not in have]
    return (not missing, missing)


def run_all_golden() -> GoldenReport:
    a = run_golden_pptx()
    b = run_golden_docx()
    return GoldenReport(results=a.results + b.results)
