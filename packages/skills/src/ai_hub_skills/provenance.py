"""Provenance records for skill execution eval results."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from pydantic import BaseModel, Field


class EvalProvenance(BaseModel):
    """Immutable provenance attached to every eval run / result artifact."""

    provenance_id: str = Field(default_factory=lambda: str(uuid4()))
    recorded_at: str = Field(default_factory=lambda: datetime.now(UTC).isoformat())

    # Skill / catalog
    skill_id: str
    skill_version: str
    skill_source: str = "first_party"  # first_party | imported | community
    skill_digest: str | None = None

    # Model / routing
    model_provider: str | None = None
    model_name: str | None = None
    model_version: str | None = None
    system_prompt_version: str | None = None

    # Tools / dataset
    tool_versions: dict[str, str] = Field(default_factory=dict)
    dataset_version: str | None = None
    fixture_ids: list[str] = Field(default_factory=list)

    # Runtime
    latency_ms: float | None = None
    cost_usd: float | None = None
    token_input: int | None = None
    token_output: int | None = None
    timeout_ms: int | None = None
    token_budget: int | None = None

    # Scores (selection vs execution kept separate)
    selection_score: float | None = None
    execution_score: float | None = None
    human_score: float | None = None
    human_reviewer: str | None = None

    # Policy
    permissions_granted: list[str] = Field(default_factory=list)
    tool_call_policy: dict[str, Any] = Field(default_factory=dict)
    quarantine: bool = False

    extra: dict[str, Any] = Field(default_factory=dict)

    def to_public_dict(self) -> dict[str, Any]:
        return self.model_dump(mode="json")
