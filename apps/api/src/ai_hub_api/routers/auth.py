from __future__ import annotations

from ai_hub_core.audit import write_audit
from ai_hub_core.auth import create_token, hash_password, verify_password
from ai_hub_core.config import HubMode, Settings, get_settings
from ai_hub_core.models import Role, User
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ai_hub_api.deps import AuthContext, get_current_user, get_db
from ai_hub_api.schemas import (
    LoginRequest,
    RegisterRequest,
    TokenResponse,
    UserOut,
)

router = APIRouter(tags=['auth'])

@router.post("/api/v1/auth/register", response_model=TokenResponse)
async def register(
    body: RegisterRequest,
    session: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> TokenResponse:
    hub = settings.load_hub_config()
    if hub.mode == HubMode.DEDICATED:
        count = await session.execute(select(User).where(User.hub_id == settings.hub_id))
        if count.scalars().first() is not None:
            raise HTTPException(400, "Dedicated hub already has an owner; ask for invite")
        role = Role.OWNER
    else:
        role = Role.MEMBER
    exists = await session.execute(
        select(User).where(User.hub_id == settings.hub_id, User.email == body.email)
    )
    if exists.scalar_one_or_none():
        raise HTTPException(400, "Email already registered")
    user = User(
        hub_id=settings.hub_id,
        email=body.email,
        password_hash=hash_password(body.password),
        display_name=body.display_name or body.email.split("@")[0],
        role=role,
    )
    session.add(user)
    await write_audit(session, hub_id=settings.hub_id, action="auth.register", details={"email": body.email})
    await session.commit()
    return tokens(settings, user)


@router.post("/api/v1/auth/login", response_model=TokenResponse)
async def login(
    body: LoginRequest,
    session: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> TokenResponse:
    result = await session.execute(
        select(User).where(User.hub_id == settings.hub_id, User.email == body.email)
    )
    user = result.scalar_one_or_none()
    if not user or not verify_password(body.password, user.password_hash):
        raise HTTPException(401, "Invalid credentials")
    await write_audit(session, hub_id=settings.hub_id, user_id=user.id, action="auth.login")
    await session.commit()
    return tokens(settings, user)


@router.get("/api/v1/me", response_model=UserOut)
async def me(ctx: AuthContext = Depends(get_current_user)) -> UserOut:
    u = ctx.user
    return UserOut(
        id=u.id,
        email=u.email,
        display_name=u.display_name,
        role=u.role.value,
        default_session_mode=u.default_session_mode,
        operator_mode_enabled=bool(u.operator_mode_enabled),
        preferred_model_tier=getattr(u, "preferred_model_tier", None) or "auto",
        thinking_level=getattr(u, "thinking_level", None) or "auto",
    )


def tokens(settings: Settings, user: User) -> TokenResponse:
    return TokenResponse(
        access_token=create_token(
            settings, subject=str(user.id), hub_id=user.hub_id, role=user.role, token_type="access"
        ),
        refresh_token=create_token(
            settings, subject=str(user.id), hub_id=user.hub_id, role=user.role, token_type="refresh"
        ),
        hub_id=user.hub_id,
        role=user.role.value,
    )


