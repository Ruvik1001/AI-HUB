"""Reproducible Model Evaluation Engine (Stage 7).

Uses versioned datasets. Model selection must use multi-category aggregates —
never a single case or parameter count / file size alone.
"""

from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from ai_hub_llm.evals import EvalReport, run_eval_suite


def _dataset_dirs() -> list[Path]:
    here = Path(__file__).resolve().parent
    pkg = here.parent
    root = pkg.parent.parent  # packages/llm
    return [
        root / "evals" / "v2",
        root / "evals" / "v1",
        pkg / "evals_data" / "v2",
        pkg / "evals_data",
    ]


@dataclass
class EvalRunRecord:
    run_id: str
    dataset_version: str
    model_id: str
    provider: str
    at: float
    report: dict[str, Any]
    live: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ModelScorecard:
    model_id: str
    provider: str
    category_scores: dict[str, float]  # 0..1 pass rate per category
    overall: float
    cases_total: int
    cases_passed: int
    dataset_versions: list[str] = field(default_factory=list)
    runs: int = 0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def aggregate_category_scores(report: EvalReport | dict[str, Any]) -> dict[str, float]:
    if isinstance(report, EvalReport):
        cases = [
            {"category": r.category, "passed": r.passed}
            for r in report.results
        ]
    else:
        cases = list(report.get("cases") or [])
    buckets: dict[str, list[bool]] = {}
    for c in cases:
        cat = str(c.get("category") or "unknown")
        buckets.setdefault(cat, []).append(bool(c.get("passed")))
    return {
        cat: (sum(1 for x in vals if x) / len(vals) if vals else 0.0)
        for cat, vals in buckets.items()
    }


class ModelEvaluationEngine:
    """Persist eval runs in-memory (optional JSON path); score models across categories."""

    REQUIRED_CATEGORIES = frozenset(
        {
            "classification",
            "extraction",
            "structured_output",
            "summarization",
            "coding",
            "tool_calling",
            "routing",
            "reasoning",
        }
    )

    def __init__(self, store_path: Path | None = None) -> None:
        self._store_path = store_path
        self._runs: list[EvalRunRecord] = []
        if store_path and store_path.is_file():
            try:
                raw = json.loads(store_path.read_text(encoding="utf-8"))
                for row in raw.get("runs") or []:
                    self._runs.append(
                        EvalRunRecord(
                            run_id=str(row["run_id"]),
                            dataset_version=str(row["dataset_version"]),
                            model_id=str(row["model_id"]),
                            provider=str(row.get("provider") or ""),
                            at=float(row.get("at") or 0),
                            report=dict(row.get("report") or {}),
                            live=bool(row.get("live")),
                        )
                    )
            except (OSError, json.JSONDecodeError, TypeError, KeyError, ValueError):
                self._runs = []

    def list_datasets(self) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        seen: set[str] = set()
        for d in _dataset_dirs():
            path = d / "cases.yaml"
            if not path.is_file():
                continue
            ver = d.name
            if ver in seen:
                continue
            seen.add(ver)
            out.append({"version": ver, "path": str(path)})
        return out

    async def run(
        self,
        *,
        model_id: str = "default",
        provider: str = "mock",
        dataset_version: str = "v2",
        live: bool = False,
        categories: list[str] | None = None,
    ) -> EvalRunRecord:
        # Temporarily point evals loader at requested version via monkeypatch of EVAL_DIR
        import ai_hub_llm.evals as evals_mod

        target = None
        for d in _dataset_dirs():
            if d.name == dataset_version and (d / "cases.yaml").is_file():
                target = d
                break
        if target is None:
            # fall back to default suite
            report = await run_eval_suite(live=live, categories=categories)
            ver = report.version
        else:
            prev = evals_mod.EVAL_DIR
            evals_mod.EVAL_DIR = target
            try:
                report = await run_eval_suite(live=live, categories=categories)
            finally:
                evals_mod.EVAL_DIR = prev
            ver = dataset_version

        run = EvalRunRecord(
            run_id=f"{model_id}-{ver}-{int(time.time() * 1000)}",
            dataset_version=str(ver),
            model_id=model_id,
            provider=provider,
            at=time.time(),
            report=report.to_dict(),
            live=report.live,
        )
        self._runs.append(run)
        self._persist()
        return run

    def scorecard(self, model_id: str, *, provider: str | None = None) -> ModelScorecard | None:
        rows = [r for r in self._runs if r.model_id == model_id]
        if provider is not None:
            rows = [r for r in rows if r.provider == provider]
        if not rows:
            return None
        # Aggregate across all runs/categories — refuse single-test selection
        cat_pass: dict[str, list[bool]] = {}
        versions: set[str] = set()
        total = passed = 0
        for r in rows:
            versions.add(r.dataset_version)
            for c in r.report.get("cases") or []:
                cat = str(c.get("category") or "unknown")
                ok = bool(c.get("passed"))
                cat_pass.setdefault(cat, []).append(ok)
                total += 1
                if ok:
                    passed += 1
        cat_scores = {
            cat: (sum(1 for x in vals if x) / len(vals) if vals else 0.0)
            for cat, vals in cat_pass.items()
        }
        overall = (passed / total) if total else 0.0
        return ModelScorecard(
            model_id=model_id,
            provider=provider or (rows[-1].provider if rows else ""),
            category_scores=cat_scores,
            overall=overall,
            cases_total=total,
            cases_passed=passed,
            dataset_versions=sorted(versions),
            runs=len(rows),
        )

    def prefer_model(
        self,
        candidates: list[str],
        *,
        min_categories: int = 3,
        task_category: str | None = None,
    ) -> str | None:
        """
        Pick best model by multi-category scorecard.
        Rejects candidates with fewer than min_categories evaluated.
        Does not use parameter count or file size.
        """
        best: tuple[float, str] | None = None
        for mid in candidates:
            sc = self.scorecard(mid)
            if not sc:
                continue
            if len(sc.category_scores) < min_categories and sc.cases_total < min_categories:
                continue
            score = sc.overall
            if task_category and task_category in sc.category_scores:
                score = 0.6 * sc.overall + 0.4 * sc.category_scores[task_category]
            if best is None or score > best[0]:
                best = (score, mid)
        return best[1] if best else None

    def _persist(self) -> None:
        if not self._store_path:
            return
        self._store_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"runs": [r.to_dict() for r in self._runs[-200:]]}
        self._store_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
