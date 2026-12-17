"""Shared process state (catalogs, ephemeral link codes)."""
from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime

from ai_hub_agents.catalog import AgentCatalog
from ai_hub_skills.catalog import SkillCatalog


@dataclass
class LinkCodeEntry:
    user_id: uuid.UUID
    expires_at: datetime


LINK_CODE_TTL_MINUTES = 15
LINK_CODES: dict[str, LinkCodeEntry] = {}
AGENT_CATALOG = AgentCatalog()
SKILL_CATALOG = SkillCatalog()
