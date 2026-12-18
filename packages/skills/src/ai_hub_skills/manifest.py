"""Typed Skill manifest — skills are procedures, not Agent personas."""

from __future__ import annotations

import hashlib
import re
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field, field_validator


class SkillTrustLevel(str, Enum):
    FIRST_PARTY = "first_party"
    TEAM = "team"
    USER = "user"
    IMPORTED = "imported"


class SkillStatus(str, Enum):
    DRAFT = "draft"
    REVIEWED = "reviewed"
    APPROVED = "approved"
    DISABLED = "disabled"
    DEPRECATED = "deprecated"
    QUARANTINED = "quarantined"


class SkillRiskLevel(str, Enum):
    READ_ONLY = "read_only"
    WRITE_REVERSIBLE = "write_reversible"
    EXECUTE = "execute"
    EXTERNAL_SEND = "external_send"
    PRODUCTION_CHANGE = "production_change"


class TriggerSpec(BaseModel):
    include: list[str] = Field(default_factory=list)
    exclude: list[str] = Field(default_factory=list)


class SkillManifest(BaseModel):
    """Canonical skill metadata. Body lives in SKILL.md beside this manifest."""

    id: str = Field(min_length=1, max_length=128)
    name: str = Field(min_length=1, max_length=200)
    version: str = "0.1.0"
    category: str = "general"
    summary: str = ""
    triggers: TriggerSpec = Field(default_factory=TriggerSpec)
    intents: list[str] = Field(default_factory=list)
    required_tools: list[str] = Field(default_factory=list)
    optional_tools: list[str] = Field(default_factory=list)
    allowed_modes: list[str] = Field(
        default_factory=lambda: ["ask", "plan", "agent", "debug", "multitask"]
    )
    risk_level: SkillRiskLevel = SkillRiskLevel.READ_ONLY
    model_capabilities: list[str] = Field(default_factory=lambda: ["tool_calling"])
    context_budget_tokens: int = Field(default=4000, ge=200, le=32000)
    dependencies: list[str] = Field(default_factory=list)
    outputs: list[str] = Field(default_factory=list)
    trust_level: SkillTrustLevel = SkillTrustLevel.FIRST_PARTY
    status: SkillStatus = SkillStatus.APPROVED
    license: str = "MIT"
    owner: str = "ai-hub"
    author: str = "ai-hub"
    source: str = "first_party"
    changelog: str = ""
    compatibility: list[str] = Field(default_factory=lambda: ["ai-hub>=0.2"])
    # Permissions are declarative only — never expand runtime authz
    permissions: list[str] = Field(default_factory=lambda: ["prompt"])
    # Progressive disclosure: section titles to prefer when budget is tight
    priority_sections: list[str] = Field(default_factory=list)
    content_hash: str | None = None

    @field_validator("id")
    @classmethod
    def _id_slug(cls, v: str) -> str:
        s = (v or "").strip().lower().replace(" ", "-")
        if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,127}", s):
            raise ValueError("id must be slug [a-z0-9_-]")
        return s

    @field_validator("allowed_modes")
    @classmethod
    def _modes(cls, v: list[str]) -> list[str]:
        allowed = {"ask", "plan", "agent", "debug", "multitask"}
        out = [m.lower().strip() for m in v if m]
        bad = [m for m in out if m not in allowed]
        if bad:
            raise ValueError(f"invalid modes: {bad}")
        return out or list(allowed)

    def to_public_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "version": self.version,
            "category": self.category,
            "summary": self.summary,
            "status": self.status.value,
            "trust_level": self.trust_level.value,
            "risk_level": self.risk_level.value,
            "allowed_modes": self.allowed_modes,
            "intents": self.intents,
            "required_tools": self.required_tools,
            "license": self.license,
            "owner": self.owner,
        }


def compute_content_hash(manifest_yaml: str, skill_md: str) -> str:
    h = hashlib.sha256()
    h.update(manifest_yaml.encode("utf-8"))
    h.update(b"\0")
    h.update(skill_md.encode("utf-8"))
    return h.hexdigest()[:16]
