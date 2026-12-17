from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from passlib.context import CryptContext

from ai_hub_core.config import Settings
from ai_hub_core.models import Role

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    return pwd_context.verify(password, password_hash)


def create_token(
    settings: Settings,
    *,
    subject: str,
    hub_id: str,
    role: Role | str,
    token_type: str = "access",
    extra: dict[str, Any] | None = None,
) -> str:
    if token_type == "access":
        expire = datetime.now(UTC) + timedelta(minutes=settings.access_token_minutes)
    else:
        expire = datetime.now(UTC) + timedelta(days=settings.refresh_token_days)
    payload: dict[str, Any] = {
        "sub": subject,
        "hub_id": hub_id,
        "role": str(role.value if isinstance(role, Role) else role),
        "type": token_type,
        "exp": expire,
        "iat": datetime.now(UTC),
        "jti": str(uuid.uuid4()),
    }
    if extra:
        payload.update(extra)
    # Explicit algorithm pin — never allow algorithm confusion
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_token(settings: Settings, token: str) -> dict[str, Any]:
    try:
        return jwt.decode(
            token,
            settings.jwt_secret,
            algorithms=[settings.jwt_algorithm],
            options={"require": ["exp", "sub", "type"]},
        )
    except jwt.PyJWTError as exc:
        raise ValueError("Invalid token") from exc
