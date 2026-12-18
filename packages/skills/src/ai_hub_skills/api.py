"""Public facade — Skills catalog, selection, evals, trust."""

from __future__ import annotations

from ai_hub_skills.catalog import LEGACY_ALIASES, Skill, SkillCatalog
from ai_hub_skills.eval_runner import (
    compare_versions,
    run_all_evals,
    run_full_eval_suite,
    run_selection_evals,
    run_skill_evals,
)
from ai_hub_skills.execution_eval import (
    ExecutionReport,
    run_all_execution_evals,
    run_execution_evals,
)
from ai_hub_skills.deps import resolve_dependencies
from ai_hub_skills.lifecycle import promote
from ai_hub_skills.manifest import SkillManifest, SkillRiskLevel, SkillStatus, SkillTrustLevel
from ai_hub_skills.pinning import ProjectSkillPolicy, rollback_pin
from ai_hub_skills.regression_gate import run_regression_gate
from ai_hub_skills.selection import SelectionResult, detect_intents, select_skills
from ai_hub_skills.trust import skills_cannot_receive_credentials, validate_import

__all__ = [
    "LEGACY_ALIASES",
    "Skill",
    "SkillCatalog",
    "SkillManifest",
    "SkillRiskLevel",
    "SkillStatus",
    "SkillTrustLevel",
    "SelectionResult",
    "ExecutionReport",
    "ProjectSkillPolicy",
    "detect_intents",
    "select_skills",
    "resolve_dependencies",
    "promote",
    "run_skill_evals",
    "run_selection_evals",
    "run_all_evals",
    "run_execution_evals",
    "run_all_execution_evals",
    "run_full_eval_suite",
    "run_regression_gate",
    "compare_versions",
    "rollback_pin",
    "validate_import",
    "skills_cannot_receive_credentials",
]
