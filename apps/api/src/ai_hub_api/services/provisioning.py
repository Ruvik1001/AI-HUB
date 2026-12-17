"""Owner/admin provisioning: Telegram link codes + issued session tokens."""
from __future__ import annotations

import secrets
import uuid
from datetime import UTC, datetime, timedelta

from ai_hub_core.audit import write_audit
from ai_hub_core.auth import create_token, hash_password
from ai_hub_core.config import Settings
from ai_hub_core.models import Role, User
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ai_hub_api.schemas import TokenResponse
from ai_hub_api.state import LINK_CODE_TTL_MINUTES, LinkCodeEntry, LINK_CODES

_ADMIN_ROLES = {Role.OWNER, Role.ADMIN}


def require_admin(actor: User) -> None:
    if actor.role not in _ADMIN_ROLES:
        raise HTTPException(403, "Only owner/admin")


def can_manage(actor: User, target: User) -> None:
    require_admin(actor)
    if target.role == Role.OWNER and actor.role != Role.OWNER:
        raise HTTPException(403, "Cannot manage owner")


def purge_expired_link_codes() -> None:
    now = datetime.now(UTC)
    dead = [c for c, e in LINK_CODES.items() if e.expires_at <= now]
    for c in dead:
        LINK_CODES.pop(c, None)


def mint_link_code(user_id: uuid.UUID) -> tuple[str, str, datetime]:
    purge_expired_link_codes()
    code = uuid.uuid4().hex[:8]
    expires_at = datetime.now(UTC) + timedelta(minutes=LINK_CODE_TTL_MINUTES)
    LINK_CODES[code] = LinkCodeEntry(user_id=user_id, expires_at=expires_at)
    return code, f"{LINK_CODE_TTL_MINUTES}m", expires_at


def consume_link_code(code: str | None) -> uuid.UUID | None:
    if not code:
        return None
    purge_expired_link_codes()
    entry = LINK_CODES.pop(str(code).strip(), None)
    if not entry:
        return None
    if entry.expires_at <= datetime.now(UTC):
        return None
    return entry.user_id


def issue_tokens(settings: Settings, user: User) -> TokenResponse:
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


async def find_user_by_email(session: AsyncSession, hub_id: str, email: str) -> User:
    email_n = email.strip().lower()
    if not email_n or "@" not in email_n:
        raise HTTPException(400, "email required")
    result = await session.execute(select(User).where(User.hub_id == hub_id, User.email == email_n))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(404, f"User not found: {email_n}")
    return user


def parse_role(role_raw: str, actor: User) -> Role:
    raw = (role_raw or "member").strip().lower()
    if raw == "owner":
        if actor.role != Role.OWNER:
            raise HTTPException(403, "Only owner can assign owner")
        return Role.OWNER
    if raw == "admin":
        return Role.ADMIN
    return Role.MEMBER


async def create_invited_user(
    session: AsyncSession,
    settings: Settings,
    actor: User,
    *,
    email: str,
    password: str | None = None,
    display_name: str | None = None,
    role_raw: str = "member",
    with_link: bool = True,
    with_tokens: bool = False,
    via: str = "api",
) -> dict:
    require_admin(actor)
    email_n = email.strip().lower()
    if not email_n or "@" not in email_n:
        raise HTTPException(400, "email required")
    role = parse_role(role_raw, actor)
    pwd = (password or "").strip()
    if len(pwd) < 8:
        pwd = secrets.token_urlsafe(10)
    exists = await session.execute(select(User).where(User.hub_id == settings.hub_id, User.email == email_n))
    if exists.scalar_one_or_none():
        raise HTTPException(400, "Email already registered")
    user = User(
        hub_id=settings.hub_id,
        email=email_n,
        password_hash=hash_password(pwd),
        display_name=(display_name or email_n.split("@")[0])[:80],
        role=role,
    )
    session.add(user)
    await session.flush()
    await write_audit(
        session,
        hub_id=settings.hub_id,
        user_id=actor.id,
        action="auth.invite",
        details={"email": email_n, "role": role.value, "via": via, "with_link": with_link, "with_tokens": with_tokens},
    )
    await session.commit()
    await session.refresh(user)

    out: dict = {
        "ok": True,
        "email": email_n,
        "password": pwd,
        "role": role.value,
        "display_name": user.display_name,
        "user_id": str(user.id),
        "note": "Передайте пароль / link-код / токены один раз.",
    }
    if with_link:
        code, hint, exp = mint_link_code(user.id)
        out["link_code"] = code
        out["link_expires_hint"] = hint
        out["link_expires_at"] = exp.isoformat()
        out["link_usage"] = f"/link {code}"
    if with_tokens:
        tok = issue_tokens(settings, user)
        out["access_token"] = tok.access_token
        out["refresh_token"] = tok.refresh_token
        out["token_type"] = tok.token_type
    return out


async def link_code_for_email(
    session: AsyncSession,
    settings: Settings,
    actor: User,
    email: str,
    *,
    via: str = "api",
) -> dict:
    target = await find_user_by_email(session, settings.hub_id, email)
    can_manage(actor, target)
    if not target.is_active:
        raise HTTPException(400, "User is disabled")
    code, hint, exp = mint_link_code(target.id)
    await write_audit(
        session,
        hub_id=settings.hub_id,
        user_id=actor.id,
        action="auth.link_code",
        details={"email": target.email, "via": via},
    )
    await session.commit()
    return {
        "ok": True,
        "email": target.email,
        "user_id": str(target.id),
        "link_code": code,
        "expires_hint": hint,
        "expires_at": exp.isoformat(),
        "usage": f"/link {code}",
        "telegram_user_id": target.telegram_user_id,
    }


async def tokens_for_email(
    session: AsyncSession,
    settings: Settings,
    actor: User,
    email: str,
    *,
    via: str = "api",
) -> dict:
    target = await find_user_by_email(session, settings.hub_id, email)
    can_manage(actor, target)
    if not target.is_active:
        raise HTTPException(400, "User is disabled")
    tok = issue_tokens(settings, target)
    await write_audit(
        session,
        hub_id=settings.hub_id,
        user_id=actor.id,
        action="auth.issue_tokens",
        details={"email": target.email, "via": via},
    )
    await session.commit()
    return {
        "ok": True,
        "email": target.email,
        "user_id": str(target.id),
        "role": target.role.value,
        "access_token": tok.access_token,
        "refresh_token": tok.refresh_token,
        "token_type": tok.token_type,
        "hub_id": tok.hub_id,
        "note": "Access ~60m, refresh ~14d. VS Code: Login или Import tokens.",
    }
