from __future__ import annotations

import uuid
from dataclasses import dataclass

from ai_hub_core.auth import decode_token
from ai_hub_core.config import Settings, get_settings
from ai_hub_core.db import get_session
from ai_hub_core.models import Role, User
from ai_hub_core.token_revoke import is_revoked
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

bearer = HTTPBearer(auto_error=False)


@dataclass
class AuthContext:
    user: User
    hub_id: str
    role: Role


async def get_db(session: AsyncSession = Depends(get_session)) -> AsyncSession:
    return session


async def _set_hub_rls(session: AsyncSession, hub_id: str) -> None:
    """Set Postgres GUC for RLS policies (no-op on SQLite)."""
    bind = session.get_bind()
    if bind is not None and bind.dialect.name == "postgresql":
        await session.execute(
            text("SELECT set_config('app.hub_id', :hub, true)"),
            {"hub": hub_id},
        )


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    settings: Settings = Depends(get_settings),
    session: AsyncSession = Depends(get_db),
) -> AuthContext:
    if credentials is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")
    try:
        payload = decode_token(settings, credentials.credentials)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)) from exc
    if payload.get("type") != "access":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token type")
    jti = str(payload.get("jti") or "")
    if jti and is_revoked(jti):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token revoked")
    user_id = uuid.UUID(payload["sub"])
    hub_id = payload["hub_id"]
    if hub_id != settings.hub_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token hub mismatch",
        )
    await _set_hub_rls(session, hub_id)
    result = await session.execute(
        select(User).where(User.id == user_id, User.hub_id == hub_id, User.is_active.is_(True))
    )
    user = result.scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")
    return AuthContext(user=user, hub_id=hub_id, role=user.role)


def require_roles(*roles: Role):
    async def _inner(ctx: AuthContext = Depends(get_current_user)) -> AuthContext:
        if ctx.role not in roles:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient role")
        return ctx

    return _inner
