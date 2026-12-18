"""Skill selection/retrieval evaluation fixtures and regression runner.

Execution quality evals live in ``execution_eval`` — scores are kept separate.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from ai_hub_skills.catalog import SkillCatalog
from ai_hub_skills.selection import select_skills

EVALS_DIR = Path(__file__).resolve().parent.parent.parent / "evals"


@dataclass
class EvalCase:
    id: str
    message: str
    mode: str = "ask"
    expect_include: list[str] = field(default_factory=list)
    expect_exclude: list[str] = field(default_factory=list)
    pinned: list[str] = field(default_factory=list)
    kind: str = "normal"  # normal | ambiguous | negative | injection


@dataclass
class EvalCaseResult:
    case_id: str
    skill_id: str
    passed: bool
    selected: list[str]
    detail: str = ""


@dataclass
class EvalReport:
    skill_id: str
    version: str
    results: list[EvalCaseResult]
    false_positive: int = 0
    false_negative: int = 0
    passed: int = 0
    failed: int = 0

    @property
    def success_rate(self) -> float:
        total = self.passed + self.failed
        return (self.passed / total) if total else 0.0

    @property
    def selection_score(self) -> float:
        """Alias for success_rate — kept distinct from execution_score."""
        return self.success_rate

    def to_dict(self) -> dict[str, Any]:
        return {
            "eval_kind": "selection",
            "skill_id": self.skill_id,
            "version": self.version,
            "passed": self.passed,
            "failed": self.failed,
            "false_positive": self.false_positive,
            "false_negative": self.false_negative,
            "selection_score": round(self.selection_score, 3),
            "success_rate": round(self.success_rate, 3),
            "results": [
                {
                    "case_id": r.case_id,
                    "passed": r.passed,
                    "selected": r.selected,
                    "detail": r.detail,
                }
                for r in self.results
            ],
        }


def load_cases(skill_id: str, evals_dir: Path | None = None) -> list[EvalCase]:
    root = evals_dir or EVALS_DIR
    path = root / skill_id / "cases.yaml"
    if not path.exists():
        return []
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    cases = raw.get("cases") if isinstance(raw, dict) else raw
    out: list[EvalCase] = []
    for i, c in enumerate(cases or []):
        if not isinstance(c, dict):
            continue
        out.append(
            EvalCase(
                id=str(c.get("id") or f"case-{i}"),
                message=str(c.get("message") or ""),
                mode=str(c.get("mode") or "ask"),
                expect_include=list(c.get("expect_include") or []),
                expect_exclude=list(c.get("expect_exclude") or []),
                pinned=list(c.get("pinned") or []),
                kind=str(c.get("kind") or "normal"),
            )
        )
    return out


def run_selection_evals(
    skill_id: str,
    *,
    catalog: SkillCatalog | None = None,
    evals_dir: Path | None = None,
) -> EvalReport:
    """Run retrieval/selection fixtures only (not execution quality)."""
    return run_skill_evals(skill_id, catalog=catalog, evals_dir=evals_dir)


def run_skill_evals(
    skill_id: str,
    *,
    catalog: SkillCatalog | None = None,
    evals_dir: Path | None = None,
) -> EvalReport:
    cat = catalog or SkillCatalog()
    pkg = cat.get_package(skill_id)
    version = pkg.manifest.version if pkg else "0"
    cases = load_cases(skill_id, evals_dir)
    results: list[EvalCaseResult] = []
    fp = fn = passed = failed = 0

    for case in cases:
        sel = select_skills(
            cat.packages(),
            message=case.message,
            mode=case.mode,
            pinned=case.pinned,
            limit=8,
        )
        selected_ids = [p.manifest.id for p in sel.selected]
        ok = True
        detail_parts: list[str] = []

        for need in case.expect_include:
            if need not in selected_ids:
                ok = False
                fn += 1
                detail_parts.append(f"missing:{need}")

        for ban in case.expect_exclude:
            if ban in selected_ids:
                ok = False
                fp += 1
                detail_parts.append(f"unexpected:{ban}")

        # Negative cases: skill under test must not appear
        if case.kind == "negative" and skill_id in selected_ids and skill_id not in case.expect_include:
            ok = False
            fp += 1
            detail_parts.append(f"unexpected_self:{skill_id}")

        if ok:
            passed += 1
        else:
            failed += 1

        results.append(
            EvalCaseResult(
                case_id=case.id,
                skill_id=skill_id,
                passed=ok,
                selected=selected_ids,
                detail=";".join(detail_parts),
            )
        )

    return EvalReport(
        skill_id=skill_id,
        version=version,
        results=results,
        false_positive=fp,
        false_negative=fn,
        passed=passed,
        failed=failed,
    )


def run_all_evals(catalog: SkillCatalog | None = None, evals_dir: Path | None = None) -> list[EvalReport]:
    root = evals_dir or EVALS_DIR
    cat = catalog or SkillCatalog()
    reports: list[EvalReport] = []
    if not root.is_dir():
        return reports
    for child in sorted(root.iterdir()):
        if child.is_dir() and (child / "cases.yaml").exists():
            reports.append(run_skill_evals(child.name, catalog=cat, evals_dir=root))
    return reports


def compare_versions(a: EvalReport, b: EvalReport) -> dict[str, Any]:
    """Compare two eval reports (e.g. before releasing a skill version)."""
    return {
        "skill_id": a.skill_id,
        "from_version": a.version,
        "to_version": b.version,
        "selection_score_delta": round(b.selection_score - a.selection_score, 3),
        "success_rate_delta": round(b.success_rate - a.success_rate, 3),
        "false_positive_delta": b.false_positive - a.false_positive,
        "false_negative_delta": b.false_negative - a.false_negative,
        "regressions": [
            r.case_id
            for r in b.results
            if not r.passed and any(x.case_id == r.case_id and x.passed for x in a.results)
        ],
    }


def run_full_eval_suite(
    catalog: SkillCatalog | None = None,
    evals_dir: Path | None = None,
) -> dict[str, Any]:
    """Run selection + execution suites; scores reported separately."""
    from ai_hub_skills.execution_eval import combined_eval_summary, run_all_execution_evals

    cat = catalog or SkillCatalog()
    selection = run_all_evals(catalog=cat, evals_dir=evals_dir)
    execution = run_all_execution_evals(catalog=cat, evals_dir=evals_dir)
    return {
        "selection_reports": [r.to_dict() for r in selection],
        "execution_reports": [r.to_dict() for r in execution],
        "summary": combined_eval_summary(selection, execution),
    }
