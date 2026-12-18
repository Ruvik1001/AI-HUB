"""Public facade — Projects domain.

Returns service handles; prefer not to leak ORM columns beyond service methods.
"""

from __future__ import annotations

from ai_hub_projects.service import ProjectService

__all__ = ["ProjectService"]
