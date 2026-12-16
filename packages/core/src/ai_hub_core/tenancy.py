from __future__ import annotations

import uuid

from sqlalchemy import Select, select

from ai_hub_core.config import HubMode
from ai_hub_core.models import User


def scoped_user_query(hub_id: str, user_id: uuid.UUID | None = None) -> Select[tuple[User]]:
    q = select(User).where(User.hub_id == hub_id, User.is_active.is_(True))
    if user_id is not None:
        q = q.where(User.id == user_id)
    return q


def assert_same_hub(resource_hub_id: str, actor_hub_id: str) -> None:
    if resource_hub_id != actor_hub_id:
        raise PermissionError("Cross-hub access denied")


def can_enable_operator_mode(*, role: str, hub_mode: HubMode) -> bool:
    # Owner only in both modes; Shared members/admins never.
    _ = hub_mode
    return role == "owner"
