from __future__ import annotations

import uuid
from dataclasses import dataclass

from ai_hub_core.auth import decode_token
from ai_hub_core.config import Settings, get_settings
from ai_hub_core.db import get_session
from ai_hub_core.models import Role, User
from ai_hub_core.rls import RlsContextError, set_hub_rls
from ai_hub_core.tenancy import resolve_hub_id_for_request
from ai_hub_core.token_revoke import is_revoked
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

bearer = HTTPBearer(auto_error=False)


@dataclass
class AuthContext:
    """Server-derived authz. ``hub_id`` is always installation settings hub (not body)."""

    user: User
    hub_id: str
    role: Role


async def get_db(session: AsyncSession = Depends(get_session)) -> AsyncSession:
    return session


async def get_db_hub_scoped(
    session: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AsyncSession:
    """DB session with installation hub RLS set — for unauthenticated auth routes.

    Fail-closed Postgres policies require ``app.hub_id`` before SELECT/INSERT on
    ``users`` / ``audit_logs``. Authenticated routes get the same via
    ``get_current_user``.
    """
    try:
        await set_hub_rls(session, settings.hub_id)
    except (RlsContextError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="tenant_context_unavailable",
        ) from exc
    return session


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
    # Server-derived hub: settings authoritative; JWT must match; never trust body hub_id
    try:
        hub_id = resolve_hub_id_for_request(settings=settings, token_hub_id=str(payload.get("hub_id") or ""))
    except PermissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token hub mismatch",
        ) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    try:
        await set_hub_rls(session, hub_id)
    except (RlsContextError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="tenant_context_unavailable",
        ) from exc
    result = await session.execute(
        select(User).where(User.id == user_id, User.hub_id == hub_id, User.is_active.is_(True))
    )
    user = result.scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")
    # Role from DB row only — never from JWT custom claims / client payload
    return AuthContext(user=user, hub_id=hub_id, role=user.role)


def require_roles(*roles: Role):
    async def _inner(ctx: AuthContext = Depends(get_current_user)) -> AuthContext:
        if ctx.role not in roles:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient role")
        return ctx

    return _inner
