"""First-party skill quality specification (purpose, fixtures, acceptance)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field


class QualitySpec(BaseModel):
    """Quality contract for a skill — separate from selection/retrieval evals."""

    skill_id: str
    version: str
    purpose: str
    non_goals: list[str] = Field(default_factory=list)
    required_context: list[str] = Field(default_factory=list)
    required_tools: list[str] = Field(default_factory=list)
    optional_tools: list[str] = Field(default_factory=list)
    risk_level: str = "medium"  # low | medium | high | critical
    trust_level: str = "first_party"  # first_party | community | imported | quarantined
    expected_output_schema: dict[str, Any] = Field(default_factory=dict)
    acceptance_rubric_family: str | None = None
    known_failure_modes: list[str] = Field(default_factory=list)
    test_fixtures: list[str] = Field(default_factory=list)
    changelog: list[str] = Field(default_factory=list)
    human_review: bool = False
    deprecated: bool = False
    deprecated_by: str | None = None
    min_eval_score: float = 0.7


def load_quality_spec(path: Path) -> QualitySpec:
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if "skill_id" not in data and path.parent.name:
        data.setdefault("skill_id", path.parent.name)
    return QualitySpec.model_validate(data)


def find_quality_spec(skill_dir: Path) -> QualitySpec | None:
    for name in ("QUALITY.yaml", "quality.yaml"):
        p = skill_dir / name
        if p.is_file():
            return load_quality_spec(p)
    return None
