from __future__ import annotations

import uuid

from ai_hub_core.audit import write_audit
from ai_hub_core.auth import decode_token, hash_password, verify_password
from ai_hub_core.config import HubMode, Settings, get_settings
from ai_hub_core.models import Role, User
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ai_hub_api.deps import AuthContext, get_current_user, get_db, get_db_hub_scoped
from ai_hub_api.schemas import (
    LoginRequest,
    RefreshRequest,
    RegisterRequest,
    TokenResponse,
    UserOut,
)

router = APIRouter(tags=['auth'])

@router.post("/api/v1/auth/register", response_model=TokenResponse)
async def register(
    body: RegisterRequest,
    session: AsyncSession = Depends(get_db_hub_scoped),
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
    session: AsyncSession = Depends(get_db_hub_scoped),
    settings: Settings = Depends(get_settings),
) -> TokenResponse:
    from ai_hub_core.rate_limit import check_rate_limit

    key = f"login:{settings.hub_id}:{body.email.lower()}"
    allowed, _ = check_rate_limit(key, limit=20, window_sec=300)
    if not allowed:
        raise HTTPException(429, "Too many login attempts; try again later")
    result = await session.execute(
        select(User).where(User.hub_id == settings.hub_id, User.email == body.email)
    )
    user = result.scalar_one_or_none()
    if not user or not verify_password(body.password, user.password_hash):
        raise HTTPException(401, "Invalid credentials")
    if not user.is_active:
        raise HTTPException(403, "Account disabled")
    await write_audit(session, hub_id=settings.hub_id, user_id=user.id, action="auth.login")
    await session.commit()
    return tokens(settings, user)


@router.post("/api/v1/auth/refresh", response_model=TokenResponse)
async def refresh(
    body: RefreshRequest,
    session: AsyncSession = Depends(get_db_hub_scoped),
    settings: Settings = Depends(get_settings),
) -> TokenResponse:
    """Exchange a refresh JWT for a new access + refresh pair (rotation + revoke old jti)."""
    from ai_hub_core.token_revoke import is_revoked, revoke_jti

    try:
        payload = decode_token(settings, body.refresh_token)
    except ValueError as exc:
        raise HTTPException(401, "Invalid refresh token") from exc
    if payload.get("type") != "refresh":
        raise HTTPException(401, "Invalid token type")
    if payload.get("hub_id") != settings.hub_id:
        raise HTTPException(401, "Wrong hub")
    jti = str(payload.get("jti") or "")
    if jti and is_revoked(jti):
        raise HTTPException(401, "Refresh token revoked")
    try:
        user_id = uuid.UUID(str(payload["sub"]))
    except (KeyError, ValueError) as exc:
        raise HTTPException(401, "Invalid refresh token") from exc
    result = await session.execute(
        select(User).where(User.id == user_id, User.hub_id == settings.hub_id)
    )
    user = result.scalar_one_or_none()
    if not user or not user.is_active:
        raise HTTPException(401, "User not found or disabled")
    if jti:
        revoke_jti(jti, ttl_sec=max(1, settings.refresh_token_days) * 86400)
    await write_audit(session, hub_id=settings.hub_id, user_id=user.id, action="auth.refresh")
    await session.commit()
    return tokens(settings, user)


@router.post("/api/v1/auth/logout")
async def logout(
    body: RefreshRequest,
    ctx: AuthContext = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> dict:
    """Revoke the presented refresh token (best-effort)."""
    from ai_hub_core.token_revoke import revoke_jti

    try:
        payload = decode_token(settings, body.refresh_token)
        if payload.get("type") == "refresh" and payload.get("jti"):
            revoke_jti(str(payload["jti"]), ttl_sec=max(1, settings.refresh_token_days) * 86400)
    except ValueError:
        pass
    return {"ok": True, "user_id": str(ctx.user.id)}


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
        active_conversation_id=getattr(u, "active_conversation_id", None),
    )


@router.post("/api/v1/users/invite")
async def invite_user(
    body: dict,
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    """Owner/admin creates a hub user. Returns password + optional Telegram link_code + tokens."""
    from ai_hub_api.services.provisioning import create_invited_user

    return await create_invited_user(
        session,
        settings,
        ctx.user,
        email=str(body.get("email") or ""),
        password=str(body.get("password") or "") or None,
        display_name=str(body.get("display_name") or "") or None,
        role_raw=str(body.get("role") or "member"),
        with_link=bool(body.get("with_link", True)),
        with_tokens=bool(body.get("with_tokens", False)),
        via="api",
    )


@router.post("/api/v1/users/link-code")
async def provision_link_code(
    body: dict,
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    """Owner/admin: mint Telegram /link code for a user email (or self if email omitted)."""
    from ai_hub_api.services.provisioning import link_code_for_email, mint_link_code

    email = str(body.get("email") or "").strip()
    if not email or email.lower() == ctx.user.email.lower():
        code, hint, exp = mint_link_code(ctx.user.id)
        return {
            "ok": True,
            "email": ctx.user.email,
            "user_id": str(ctx.user.id),
            "link_code": code,
            "expires_hint": hint,
            "expires_at": exp.isoformat(),
            "usage": f"/link {code}",
            "telegram_user_id": ctx.user.telegram_user_id,
        }
    return await link_code_for_email(session, settings, ctx.user, email, via="api")


@router.post("/api/v1/users/tokens")
async def provision_tokens(
    body: dict,
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    """Owner/admin: issue access+refresh JWT pair for a user (by email)."""
    from ai_hub_api.services.provisioning import tokens_for_email

    email = str(body.get("email") or "").strip()
    if not email:
        raise HTTPException(400, "email required")
    return await tokens_for_email(session, settings, ctx.user, email, via="api")


def tokens(settings: Settings, user: User) -> TokenResponse:
    from ai_hub_api.services.provisioning import issue_tokens

    return issue_tokens(settings, user)


def _require_admin(ctx: AuthContext) -> None:
    if ctx.user.role not in {Role.OWNER, Role.ADMIN}:
        raise HTTPException(403, "Only owner/admin")


@router.get("/api/v1/users")
async def list_users(
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> list[dict]:
    _require_admin(ctx)
    result = await session.execute(
        select(User).where(User.hub_id == settings.hub_id).order_by(User.created_at.asc())
    )
    users = list(result.scalars().all())
    return [
        {
            "id": str(u.id),
            "email": u.email,
            "display_name": u.display_name,
            "role": u.role.value,
            "is_active": bool(u.is_active),
            "telegram_user_id": u.telegram_user_id,
            "created_at": u.created_at.isoformat() if u.created_at else None,
        }
        for u in users
    ]


@router.patch("/api/v1/users/{user_id}")
async def update_user(
    user_id: uuid.UUID,
    body: dict,
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    """Admin: set password, block/unblock, rename, role (owner only for role=owner)."""
    _require_admin(ctx)
    result = await session.execute(
        select(User).where(User.hub_id == settings.hub_id, User.id == user_id)
    )
    target = result.scalar_one_or_none()
    if not target:
        raise HTTPException(404, "User not found")
    if target.id == ctx.user.id and body.get("is_active") is False:
        raise HTTPException(400, "Cannot disable yourself")
    if target.role == Role.OWNER and ctx.user.role != Role.OWNER:
        raise HTTPException(403, "Cannot modify owner")

    changes: dict = {}
    if "password" in body and body.get("password"):
        pwd = str(body.get("password") or "")
        if len(pwd) < 8:
            raise HTTPException(400, "password min 8 chars")
        target.password_hash = hash_password(pwd)
        changes["password"] = "set"
    if "is_active" in body and body.get("is_active") is not None:
        target.is_active = bool(body.get("is_active"))
        changes["is_active"] = target.is_active
    if "display_name" in body and body.get("display_name") is not None:
        target.display_name = str(body.get("display_name") or "")[:80]
        changes["display_name"] = target.display_name
    if "role" in body and body.get("role"):
        role_raw = str(body.get("role") or "").lower()
        if role_raw == "owner" and ctx.user.role != Role.OWNER:
            raise HTTPException(403, "Only owner can assign owner")
        try:
            target.role = Role(role_raw)
            changes["role"] = target.role.value
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(400, "role must be owner|admin|member") from exc

    if not changes:
        raise HTTPException(400, "nothing to update")
    await write_audit(
        session,
        hub_id=settings.hub_id,
        user_id=ctx.user.id,
        action="users.update",
        details={"target": str(target.id), "email": target.email, **changes},
    )
    await session.commit()
    return {
        "ok": True,
        "id": str(target.id),
        "email": target.email,
        "role": target.role.value,
        "is_active": bool(target.is_active),
        "display_name": target.display_name,
        "changes": changes,
    }


@router.delete("/api/v1/users/{user_id}")
async def delete_user(
    user_id: uuid.UUID,
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    _require_admin(ctx)
    result = await session.execute(
        select(User).where(User.hub_id == settings.hub_id, User.id == user_id)
    )
    target = result.scalar_one_or_none()
    if not target:
        raise HTTPException(404, "User not found")
    if target.id == ctx.user.id:
        raise HTTPException(400, "Cannot delete yourself")
    if target.role == Role.OWNER and ctx.user.role != Role.OWNER:
        raise HTTPException(403, "Cannot delete owner")
    email = target.email
    await session.delete(target)
    await write_audit(
        session,
        hub_id=settings.hub_id,
        user_id=ctx.user.id,
        action="users.delete",
        details={"email": email, "deleted_id": str(user_id)},
    )
    await session.commit()
    return {"ok": True, "deleted_id": str(user_id), "email": email}


