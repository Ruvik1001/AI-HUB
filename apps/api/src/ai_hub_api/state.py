"""Shared process state (catalogs, ephemeral link codes)."""
from __future__ import annotations

import uuid

from ai_hub_agents.catalog import AgentCatalog
from ai_hub_skills.catalog import SkillCatalog

LINK_CODES: dict[str, uuid.UUID] = {}
AGENT_CATALOG = AgentCatalog()
SKILL_CATALOG = SkillCatalog()
