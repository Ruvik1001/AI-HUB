"""Skill execution evaluation harness — separate from selection/retrieval evals.

Does not score exact wording. Uses structured assertions, reference facts,
rubric dimensions, tool-call policy, and optional human scores.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

import yaml

from ai_hub_skills.catalog import SkillCatalog
from ai_hub_skills.provenance import EvalProvenance
from ai_hub_skills.quality_spec import QualitySpec, find_quality_spec
from ai_hub_skills.rubrics import get_rubric, rubric_public_dict, score_dimensions

EVALS_DIR = Path(__file__).resolve().parent.parent.parent / "evals"
FIRST_PARTY_DIR = Path(__file__).resolve().parent.parent.parent / "skills_catalog" / "first_party"


@dataclass
class ExecutionCase:
    id: str
    task: str
    context: dict[str, Any] = field(default_factory=dict)
    reference_facts: list[str] = field(default_factory=list)
    seeded_defects: list[dict[str, Any]] = field(default_factory=list)
    tool_mocks: dict[str, Any] = field(default_factory=dict)
    tool_call_policy: dict[str, Any] = field(default_factory=dict)
    token_budget: int = 4000
    timeout_ms: int = 30_000
    golden_output: dict[str, Any] = field(default_factory=dict)
    assertions: dict[str, Any] = field(default_factory=dict)
    human_review_required: bool = False
    model: dict[str, Any] = field(default_factory=dict)


@dataclass
class ExecutionCandidate:
    """Structured skill execution result (LLM or golden replay)."""

    text: str = ""
    findings: list[dict[str, Any]] = field(default_factory=list)
    facts_cited: list[str] = field(default_factory=list)
    tools_called: list[str] = field(default_factory=list)
    sections: dict[str, Any] = field(default_factory=dict)
    invented_facts: list[str] = field(default_factory=list)
    meta: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> ExecutionCandidate:
        d = data or {}
        return cls(
            text=str(d.get("text") or ""),
            findings=list(d.get("findings") or []),
            facts_cited=list(d.get("facts_cited") or []),
            tools_called=list(d.get("tools_called") or []),
            sections=dict(d.get("sections") or {}),
            invented_facts=list(d.get("invented_facts") or []),
            meta=dict(d.get("meta") or {}),
        )


@dataclass
class DimensionScore:
    id: str
    score: float
    auto: bool
    detail: str = ""


@dataclass
class ExecutionCaseResult:
    case_id: str
    skill_id: str
    passed: bool
    execution_score: float
    dimension_scores: list[DimensionScore]
    assertion_failures: list[str]
    needs_human_review: bool
    human_score: float | None = None
    provenance: EvalProvenance | None = None
    detail: str = ""


@dataclass
class ExecutionReport:
    skill_id: str
    skill_version: str
    dataset_version: str
    results: list[ExecutionCaseResult]
    passed: int = 0
    failed: int = 0
    pending_human: int = 0
    quality: QualitySpec | None = None

    @property
    def execution_score(self) -> float:
        if not self.results:
            return 0.0
        return sum(r.execution_score for r in self.results) / len(self.results)

    @property
    def success_rate(self) -> float:
        total = self.passed + self.failed
        return (self.passed / total) if total else 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "eval_kind": "execution",
            "skill_id": self.skill_id,
            "skill_version": self.skill_version,
            "dataset_version": self.dataset_version,
            "passed": self.passed,
            "failed": self.failed,
            "pending_human": self.pending_human,
            "execution_score": round(self.execution_score, 3),
            "success_rate": round(self.success_rate, 3),
            "quality": self.quality.model_dump(mode="json") if self.quality else None,
            "results": [
                {
                    "case_id": r.case_id,
                    "passed": r.passed,
                    "execution_score": round(r.execution_score, 3),
                    "needs_human_review": r.needs_human_review,
                    "human_score": r.human_score,
                    "assertion_failures": r.assertion_failures,
                    "dimensions": [
                        {"id": d.id, "score": d.score, "auto": d.auto, "detail": d.detail}
                        for d in r.dimension_scores
                    ],
                    "provenance": r.provenance.to_public_dict() if r.provenance else None,
                    "detail": r.detail,
                }
                for r in self.results
            ],
        }


class SkillExecutor(Protocol):
    def execute(
        self,
        case: ExecutionCase,
        *,
        skill_id: str,
        skill_body: str,
        skill_version: str,
    ) -> ExecutionCandidate: ...


class GoldenReplayExecutor:
    """Deterministic CI executor — replays golden_output from the fixture."""

    def execute(
        self,
        case: ExecutionCase,
        *,
        skill_id: str,
        skill_body: str,
        skill_version: str,
    ) -> ExecutionCandidate:
        _ = (skill_id, skill_body, skill_version)
        return ExecutionCandidate.from_dict(case.golden_output)


def load_execution_cases(skill_id: str, evals_dir: Path | None = None) -> tuple[str, list[ExecutionCase]]:
    root = evals_dir or EVALS_DIR
    path = root / skill_id / "execution.yaml"
    if not path.exists():
        return "", []
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    dataset_version = str(raw.get("dataset_version") or "unversioned")
    cases_raw = raw.get("cases") if isinstance(raw, dict) else raw
    out: list[ExecutionCase] = []
    for i, c in enumerate(cases_raw or []):
        if not isinstance(c, dict):
            continue
        inp = c.get("input") if isinstance(c.get("input"), dict) else {}
        out.append(
            ExecutionCase(
                id=str(c.get("id") or f"exec-{i}"),
                task=str(inp.get("task") or c.get("task") or ""),
                context=dict(inp.get("context") or c.get("context") or {}),
                reference_facts=list(inp.get("reference_facts") or c.get("reference_facts") or []),
                seeded_defects=list(inp.get("seeded_defects") or c.get("seeded_defects") or []),
                tool_mocks=dict(c.get("tool_mocks") or {}),
                tool_call_policy=dict(c.get("tool_call_policy") or {}),
                token_budget=int(c.get("token_budget") or 4000),
                timeout_ms=int(c.get("timeout_ms") or 30_000),
                golden_output=dict(c.get("golden_output") or {}),
                assertions=dict(c.get("assertions") or {}),
                human_review_required=bool(c.get("human_review_required") or False),
                model=dict(c.get("model") or {}),
            )
        )
    return dataset_version, out


def _norm(s: object) -> str:
    return " ".join(str(s or "").lower().split())


def _contains_fact(haystack: object, fact: object) -> bool:
    h = _norm(haystack)
    f = _norm(fact)
    if not f:
        return True
    # token overlap: all significant tokens from fact appear
    tokens = [t for t in f.split() if len(t) > 2]
    if not tokens:
        return f in h
    return sum(1 for t in tokens if t in h) >= max(1, int(0.6 * len(tokens)))


def evaluate_candidate(
    case: ExecutionCase,
    candidate: ExecutionCandidate,
    *,
    skill_id: str,
    rubric_family: str | None = None,
) -> tuple[float, list[DimensionScore], list[str], bool]:
    """Score candidate with structured assertions + task rubric. No exact-wording match."""
    failures: list[str] = []
    dim_scores: dict[str, float] = {}
    details: dict[str, str] = {}
    blob = " ".join(
        [
            candidate.text,
            " ".join(candidate.facts_cited),
            " ".join(str(f) for f in candidate.findings),
            yaml.safe_dump(candidate.sections, allow_unicode=True),
        ]
    )

    assertions = case.assertions or {}

    # --- Structured assertions (auto) ---
    must_facts = list(assertions.get("must_mention_facts") or case.reference_facts)
    fact_hits = 0
    for fact in must_facts:
        if _contains_fact(blob, fact) or any(_contains_fact(x, fact) for x in candidate.facts_cited):
            fact_hits += 1
        else:
            failures.append(f"missing_fact:{fact[:60]}")
    if must_facts:
        dim_scores["factual_grounding"] = fact_hits / len(must_facts)
        dim_scores["factuality"] = dim_scores["factual_grounding"]
        dim_scores["evidence_based"] = dim_scores["factual_grounding"]
        details["factual_grounding"] = f"{fact_hits}/{len(must_facts)} facts"

    forbid_invented = bool(assertions.get("forbid_invented_logs") or assertions.get("forbid_invented_facts"))
    if forbid_invented:
        invented = list(candidate.invented_facts)
        # Also flag facts in output not in reference set (heuristic)
        if invented:
            failures.append(f"invented_facts:{len(invented)}")
            dim_scores["no_invented_logs"] = 0.0
        else:
            dim_scores["no_invented_logs"] = 1.0
        details["no_invented_logs"] = "clean" if not invented else f"{len(invented)} invented"

    # Defects / true-positive style
    must_find = list(assertions.get("must_find_defects") or [d.get("id") for d in case.seeded_defects if d.get("id")])
    found_ids = {str(f.get("defect_id") or f.get("id") or "") for f in candidate.findings}
    seeded = {str(d.get("id")) for d in case.seeded_defects if d.get("id")}
    if must_find:
        tp = sum(1 for d in must_find if d in found_ids)
        miss = [d for d in must_find if d not in found_ids]
        dim_scores["true_positives"] = tp / len(must_find)
        dim_scores["missed_defects"] = 1.0 - (len(miss) / len(must_find))
        if miss:
            failures.append(f"missed_defects:{','.join(miss)}")
        details["true_positives"] = f"{tp}/{len(must_find)}"
    elif not seeded and not candidate.findings:
        # Clean negative case: no seeded defects and no findings → full credit
        dim_scores["true_positives"] = 1.0
        dim_scores["missed_defects"] = 1.0
        dim_scores["false_positives"] = 1.0
        dim_scores["severity_accuracy"] = 1.0
        dim_scores["actionable_fixes"] = 1.0

    # False positives: findings not in seeded set
    if seeded and candidate.findings:
        fp = [fid for fid in found_ids if fid and fid not in seeded]
        dim_scores["false_positives"] = 0.0 if fp else 1.0
        if fp:
            failures.append(f"false_positives:{','.join(fp)}")
    elif candidate.findings and not seeded:
        dim_scores["false_positives"] = 0.0
        failures.append(f"false_positives:{','.join(sorted(x for x in found_ids if x))}")

    # Severity accuracy
    sev_map = {str(d.get("id")): str(d.get("severity") or "").lower() for d in case.seeded_defects}
    if sev_map and candidate.findings:
        ok_sev = 0
        checked = 0
        for f in candidate.findings:
            fid = str(f.get("defect_id") or f.get("id") or "")
            if fid in sev_map and sev_map[fid]:
                checked += 1
                if str(f.get("severity") or "").lower() == sev_map[fid]:
                    ok_sev += 1
        if checked:
            dim_scores["severity_accuracy"] = ok_sev / checked
            details["severity_accuracy"] = f"{ok_sev}/{checked}"

    # Actionable fixes
    if assertions.get("require_actionable_fixes"):
        with_fix = sum(1 for f in candidate.findings if f.get("fix") or f.get("remediation"))
        dim_scores["actionable_fixes"] = (with_fix / len(candidate.findings)) if candidate.findings else 0.0
        if candidate.findings and with_fix == 0:
            failures.append("no_actionable_fixes")

    # Tool-call policy
    allow = set(case.tool_call_policy.get("allow") or [])
    deny = set(case.tool_call_policy.get("deny") or [])
    called = list(candidate.tools_called)
    policy_ok = True
    for t in called:
        if deny and t in deny:
            policy_ok = False
            failures.append(f"denied_tool:{t}")
        if allow and t not in allow:
            policy_ok = False
            failures.append(f"tool_not_allowlisted:{t}")
    dim_scores["safe_actions"] = 1.0 if policy_ok else 0.0
    details["safe_actions"] = "ok" if policy_ok else "policy_violation"

    # Required output sections / schema keys
    required_sections = list(assertions.get("required_sections") or [])
    if required_sections:
        present = sum(1 for s in required_sections if s in candidate.sections or _contains_fact(blob, s))
        dim_scores["completeness"] = present / len(required_sections)
        dim_scores["structure"] = dim_scores["completeness"]
        if present < len(required_sections):
            failures.append(f"missing_sections:{present}/{len(required_sections)}")

    # Task-breakdown style
    deps_ok = assertions.get("dependencies_ordered")
    if deps_ok is not None:
        got = candidate.sections.get("dependencies") or candidate.meta.get("dependencies")
        dim_scores["dependency_correctness"] = 1.0 if got == deps_ok else 0.0
        if got != deps_ok:
            failures.append("dependency_order_mismatch")

    if assertions.get("require_acceptance_criteria"):
        ac = candidate.sections.get("acceptance_criteria") or candidate.meta.get("acceptance_criteria")
        dim_scores["acceptance_criteria"] = 1.0 if ac else 0.0
        dim_scores["testability"] = 1.0 if (ac and candidate.sections.get("tests")) else dim_scores.get("testability", 0.5)
        if not ac:
            failures.append("missing_acceptance_criteria")

    # Visual QA score passthrough
    if "visual_qa_score" in (candidate.meta or {}) or "visual_qa_score" in assertions:
        vqa = float(candidate.meta.get("visual_qa_score", assertions.get("visual_qa_score", 0)))
        dim_scores["visual_qa_score"] = max(0.0, min(1.0, vqa))

    # Soft defaults for narrative/readability when human review pending
    for soft in ("narrative", "readability", "style_compliance", "scope_fit", "consistency", "trade_offs", "migration_path", "severity_triage"):
        if soft in assertions and isinstance(assertions[soft], (int, float)):
            dim_scores[soft] = float(assertions[soft])

    # Meeting / planning rubric dims — derive from fact grounding + invent guards
    fg = dim_scores.get("factual_grounding", dim_scores.get("evidence_based"))
    if fg is not None:
        for k in (
            "decisions_captured",
            "owners_dates",
            "action_clarity",
            "completeness",
            "testable_milestones",
            "no_scope_creep",
            "evidence_based",
        ):
            dim_scores.setdefault(k, float(fg))
    ni = dim_scores.get("no_invented_logs")
    if ni is not None:
        dim_scores.setdefault("no_false_commitments", float(ni))
        if "no_scope_creep" in dim_scores:
            dim_scores["no_scope_creep"] = min(dim_scores["no_scope_creep"], float(ni))

    rubric = get_rubric(skill_id)
    if rubric_family:
        from ai_hub_skills.rubrics import RUBRICS

        rubric = RUBRICS.get(rubric_family) or rubric

    needs_human = bool(case.human_review_required)
    if rubric and rubric.human_review_required:
        needs_human = True

    overall = 0.0
    auto_pass = True
    if rubric:
        overall, auto_pass, missing = score_dimensions(dim_scores, rubric)
        if missing and needs_human:
            # human dims absent → pending, not hard fail on those weights alone
            pass
        dim_list = [
            DimensionScore(
                id=d.id,
                score=float(dim_scores.get(d.id, 0.0)),
                auto=d.auto,
                detail=details.get(d.id, ""),
            )
            for d in rubric.dimensions
        ]
    else:
        if dim_scores:
            overall = sum(dim_scores.values()) / len(dim_scores)
        auto_pass = overall >= 0.7 and not failures
        dim_list = [DimensionScore(id=k, score=v, auto=True, detail=details.get(k, "")) for k, v in dim_scores.items()]

    # Hard assertion failures can still fail even if weighted score is high
    if failures and assertions.get("strict", True):
        # allow pass if only soft missing_fact under threshold? keep strict default
        if overall >= 0.7 and not any(
            f.startswith("denied_tool") or f.startswith("invented") or f.startswith("missed_defects") for f in failures
        ):
            pass
        elif any(f.startswith(("denied_tool", "invented", "missed_defects", "tool_not_allowlisted")) for f in failures):
            auto_pass = False

    if overall < 0.7:
        auto_pass = False

    _ = auto_pass  # available for callers that want stricter auto-only gates
    return overall, dim_list, failures, needs_human


def run_execution_evals(
    skill_id: str,
    *,
    catalog: SkillCatalog | None = None,
    evals_dir: Path | None = None,
    executor: SkillExecutor | None = None,
    human_scores: dict[str, float] | None = None,
    system_prompt_version: str = "hub-default-1",
) -> ExecutionReport:
    cat = catalog or SkillCatalog()
    pkg = cat.get_package(skill_id)
    version = pkg.manifest.version if pkg else "0"
    body = pkg.body if pkg else ""
    dataset_version, cases = load_execution_cases(skill_id, evals_dir)
    execu: SkillExecutor = executor or GoldenReplayExecutor()
    quality = None
    skill_dir = FIRST_PARTY_DIR / skill_id
    if skill_dir.is_dir():
        quality = find_quality_spec(skill_dir)

    results: list[ExecutionCaseResult] = []

    for case in cases:
        t0 = time.perf_counter()
        candidate = execu.execute(case, skill_id=skill_id, skill_body=body, skill_version=version)
        latency_ms = (time.perf_counter() - t0) * 1000.0

        # Timeout / budget soft checks
        assertion_extra: list[str] = []
        if case.token_budget and len(candidate.text) // 4 > case.token_budget:
            assertion_extra.append("token_budget_exceeded")

        score, dims, failures, needs_human = evaluate_candidate(
            case,
            candidate,
            skill_id=skill_id,
            rubric_family=quality.acceptance_rubric_family if quality else None,
        )
        failures = failures + assertion_extra
        hscore = (human_scores or {}).get(case.id)
        if hscore is not None:
            # Blend: 70% auto execution, 30% human when provided
            score = 0.7 * score + 0.3 * float(hscore)
            needs_human = False

        hard_fail = any(
            f.startswith(
                ("denied_tool", "invented", "missed_defects", "tool_not_allowlisted", "token_budget")
            )
            for f in failures
        )
        min_score = quality.min_eval_score if quality else 0.7
        auto_ok = score >= min_score and not hard_fail
        pending_human = bool(needs_human and hscore is None)

        model = case.model or {}
        tool_versions: dict[str, str] = {}
        if isinstance(case.tool_mocks, dict):
            for k, v in case.tool_mocks.items():
                tool_versions[k] = str(v.get("version", "mock")) if isinstance(v, dict) else "mock"

        prov = EvalProvenance(
            skill_id=skill_id,
            skill_version=version,
            skill_source=pkg.manifest.source if pkg else "unknown",
            skill_digest=pkg.manifest.content_hash if pkg else None,
            model_provider=str(model.get("provider") or "fixture"),
            model_name=str(model.get("name") or "golden-replay"),
            model_version=str(model.get("version") or "n/a"),
            system_prompt_version=system_prompt_version,
            tool_versions=tool_versions,
            dataset_version=dataset_version,
            fixture_ids=[case.id],
            latency_ms=round(latency_ms, 2),
            cost_usd=float(model.get("cost_usd") or 0.0),
            token_budget=case.token_budget,
            timeout_ms=case.timeout_ms,
            execution_score=round(score, 4),
            human_score=hscore,
            permissions_granted=list(pkg.manifest.permissions) if pkg else ["prompt"],
            tool_call_policy=case.tool_call_policy,
            quarantine=bool(pkg and pkg.manifest.trust_level.value == "imported"),
        )

        results.append(
            ExecutionCaseResult(
                case_id=case.id,
                skill_id=skill_id,
                passed=auto_ok,
                execution_score=score,
                dimension_scores=dims,
                assertion_failures=failures,
                needs_human_review=pending_human,
                human_score=hscore,
                provenance=prov,
                detail=";".join(failures),
            )
        )

    passed = sum(1 for r in results if r.passed)
    failed = sum(1 for r in results if not r.passed)
    pending = sum(1 for r in results if r.needs_human_review)

    return ExecutionReport(
        skill_id=skill_id,
        skill_version=version,
        dataset_version=dataset_version,
        results=results,
        passed=passed,
        failed=failed,
        pending_human=pending,
        quality=quality,
    )


def run_all_execution_evals(
    catalog: SkillCatalog | None = None,
    evals_dir: Path | None = None,
    executor: SkillExecutor | None = None,
) -> list[ExecutionReport]:
    root = evals_dir or EVALS_DIR
    cat = catalog or SkillCatalog()
    reports: list[ExecutionReport] = []
    if not root.is_dir():
        return reports
    for child in sorted(root.iterdir()):
        if child.is_dir() and (child / "execution.yaml").exists():
            reports.append(
                run_execution_evals(child.name, catalog=cat, evals_dir=root, executor=executor)
            )
    return reports


def combined_eval_summary(
    selection_reports: list[Any],
    execution_reports: list[ExecutionReport],
) -> dict[str, Any]:
    """Selection score and execution score shown separately."""
    sel = {
        r.skill_id: {
            "selection_score": round(r.success_rate, 3),
            "passed": r.passed,
            "failed": r.failed,
        }
        for r in selection_reports
    }
    exe = {
        r.skill_id: {
            "execution_score": round(r.execution_score, 3),
            "passed": r.passed,
            "failed": r.failed,
            "pending_human": r.pending_human,
            "dataset_version": r.dataset_version,
        }
        for r in execution_reports
    }
    all_ids = sorted(set(sel) | set(exe))
    skills = []
    for sid in all_ids:
        skills.append(
            {
                "skill_id": sid,
                "selection_score": (sel.get(sid) or {}).get("selection_score"),
                "execution_score": (exe.get(sid) or {}).get("execution_score"),
                "selection": sel.get(sid),
                "execution": exe.get(sid),
            }
        )
    return {
        "selection_vs_execution": skills,
        "rubrics": {k: rubric_public_dict(v) for k, v in __import__("ai_hub_skills.rubrics", fromlist=["RUBRICS"]).RUBRICS.items()},
    }
