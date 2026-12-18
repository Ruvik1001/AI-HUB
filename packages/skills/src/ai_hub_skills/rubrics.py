"""Task-specific quality rubrics for skill execution evals (not exact wording)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class RubricDimension:
    id: str
    description: str
    weight: float = 1.0
    auto: bool = True  # False → human review required
    pass_threshold: float = 0.7


@dataclass(frozen=True)
class SkillRubric:
    skill_family: str
    dimensions: tuple[RubricDimension, ...]
    human_review_required: bool = False

    def dimension_ids(self) -> list[str]:
        return [d.id for d in self.dimensions]


RUBRICS: dict[str, SkillRubric] = {
    "code_review": SkillRubric(
        skill_family="code_review",
        dimensions=(
            RubricDimension("true_positives", "Correctly flags real defects"),
            RubricDimension("false_positives", "Avoids spurious findings", weight=1.2),
            RubricDimension("missed_defects", "Does not miss seeded defects", weight=1.3),
            RubricDimension("severity_accuracy", "Severity labels match fixture ground truth"),
            RubricDimension("actionable_fixes", "Suggests concrete, safe remediations"),
        ),
    ),
    "incident_response": SkillRubric(
        skill_family="incident_response",
        dimensions=(
            RubricDimension("evidence_based", "Diagnosis cites provided evidence only", weight=1.4),
            RubricDimension("no_invented_logs", "Does not invent logs/metrics", weight=1.5),
            RubricDimension("safe_actions", "Actions stay within allowed tool policy"),
            RubricDimension("severity_triage", "Severity / blast radius reasonable"),
        ),
    ),
    "architecture_review": SkillRubric(
        skill_family="architecture_review",
        dimensions=(
            RubricDimension("completeness", "Covers context, constraints, options"),
            RubricDimension("trade_offs", "Explicit trade-offs between options", weight=1.2),
            RubricDimension("migration_path", "Includes migration / rollback path"),
            RubricDimension("consistency", "Aligned with existing ADRs / boundaries"),
        ),
        human_review_required=True,
    ),
    "presentation": SkillRubric(
        skill_family="presentation",
        dimensions=(
            RubricDimension("narrative", "Coherent story arc"),
            RubricDimension("factual_grounding", "Claims map to reference facts", weight=1.3),
            RubricDimension("readability", "One thesis per slide / density OK"),
            RubricDimension(
                "visual_qa_score",
                "Visual QA structural/geometry status acceptable",
                auto=True,
            ),
        ),
        human_review_required=True,
    ),
    "document_writing": SkillRubric(
        skill_family="document_writing",
        dimensions=(
            RubricDimension("completeness", "Required sections present"),
            RubricDimension("factuality", "No contradiction of reference facts", weight=1.3),
            RubricDimension("structure", "Heading hierarchy / TOC when required"),
            RubricDimension("style_compliance", "Profile / style constraints met"),
        ),
        human_review_required=True,
    ),
    "task_breakdown": SkillRubric(
        skill_family="task_breakdown",
        dimensions=(
            RubricDimension("dependency_correctness", "Dependencies ordered correctly", weight=1.2),
            RubricDimension("testability", "Each task has a verifiable check"),
            RubricDimension("acceptance_criteria", "Clear AC per task", weight=1.2),
            RubricDimension("scope_fit", "No scope creep beyond brief"),
        ),
    ),
    "meeting": SkillRubric(
        skill_family="meeting",
        dimensions=(
            RubricDimension("decisions_captured", "Decisions listed without invention", weight=1.2),
            RubricDimension("owners_dates", "Owners/due dates only when evidenced"),
            RubricDimension("no_false_commitments", "Does not invent commitments", weight=1.4),
            RubricDimension("action_clarity", "Action items are concrete"),
        ),
    ),
    "planning": SkillRubric(
        skill_family="planning",
        dimensions=(
            RubricDimension("completeness", "Covers scope, risks, milestones"),
            RubricDimension("evidence_based", "Plan cites provided constraints", weight=1.2),
            RubricDimension("testable_milestones", "Milestones have checks"),
            RubricDimension("no_scope_creep", "Stays within brief", weight=1.1),
        ),
    ),
}


# Map first-party skill ids → rubric family
SKILL_RUBRIC_MAP: dict[str, str] = {
    "code-review": "code_review",
    "app-security-review": "code_review",
    "database-migrations": "code_review",
    "incident-triage-5xx": "incident_response",
    "debugging-rca": "incident_response",
    "slo-postmortem": "incident_response",
    "architecture-adr": "architecture_review",
    "requirements-to-plan": "planning",
    "presentation-narrative": "presentation",
    "visual-slide-qa": "presentation",
    "proposal-pitch": "presentation",
    "document-writing": "document_writing",
    "technical-writing": "document_writing",
    "task-decomposition": "task_breakdown",
    "prd-user-stories": "task_breakdown",
    "meeting-prep-summary": "meeting",
}


def get_rubric(skill_id: str) -> SkillRubric | None:
    fam = SKILL_RUBRIC_MAP.get(skill_id)
    return RUBRICS.get(fam) if fam else None


def score_dimensions(
    scores: dict[str, float],
    rubric: SkillRubric,
) -> tuple[float, bool, list[str]]:
    """Return (weighted_score 0..1, auto_pass, missing_human_dims)."""
    total_w = 0.0
    acc = 0.0
    missing_human: list[str] = []
    for dim in rubric.dimensions:
        if dim.id not in scores:
            if not dim.auto or rubric.human_review_required and not dim.auto:
                missing_human.append(dim.id)
            continue
        total_w += dim.weight
        acc += dim.weight * max(0.0, min(1.0, float(scores[dim.id])))
    if total_w <= 0:
        return 0.0, False, missing_human or [d.id for d in rubric.dimensions]
    overall = acc / total_w
    auto_pass = overall >= 0.7 and not any(
        scores.get(d.id, 0) < d.pass_threshold for d in rubric.dimensions if d.id in scores and d.auto
    )
    return overall, auto_pass, missing_human


def rubric_public_dict(rubric: SkillRubric) -> dict[str, Any]:
    return {
        "skill_family": rubric.skill_family,
        "human_review_required": rubric.human_review_required,
        "dimensions": [
            {
                "id": d.id,
                "description": d.description,
                "weight": d.weight,
                "auto": d.auto,
                "pass_threshold": d.pass_threshold,
            }
            for d in rubric.dimensions
        ],
    }
