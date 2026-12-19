from __future__ import annotations

import uuid

from ai_hub_core.audit import write_audit
from ai_hub_core.models import UserProvider
from ai_hub_core.secret_box import decrypt_token_blob, encrypt_token_blob
from ai_hub_llm.safety import key_fingerprint, validate_provider_base_url
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ai_hub_api.deps import AuthContext, get_current_user, get_db

router = APIRouter(tags=["user-providers"])


class UserProviderIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    kind: str = "openai_compatible"
    base_url: str
    models: list[str] = Field(default_factory=list)
    api_key: str = ""
    allow_lan: bool = False
    enabled: bool = True


def _public(row: UserProvider) -> dict:
    fingerprint = None
    has_key = bool(row.secret_blob)
    if has_key:
        try:
            blob = decrypt_token_blob(row.secret_blob)
            fingerprint = key_fingerprint(str(blob.get("api_key") or ""))
        except ValueError:
            fingerprint = "****"
    return {
        "id": str(row.id),
        "name": row.name,
        "kind": row.kind,
        "base_url": row.base_url,
        "models": list(row.models or []),
        "allow_lan": bool(row.allow_lan),
        "enabled": bool(row.enabled),
        "has_api_key": has_key,
        "key_fingerprint": fingerprint,
    }


def _validate_url(base_url: str, allow_lan: bool) -> None:
    ok, err = validate_provider_base_url(
        base_url,
        allow_http_local=allow_lan,
        allow_loopback=allow_lan,
        allow_lan=allow_lan,
    )
    if not ok:
        raise HTTPException(400, err or "invalid_base_url")
    if allow_lan is False:
        return
    # Consent is required for LAN/loopback; caller must set allow_lan explicitly.


@router.get("/api/v1/user-providers")
async def list_user_providers(
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> list[dict]:
    q = await session.execute(
        select(UserProvider).where(
            UserProvider.hub_id == ctx.hub_id,
            UserProvider.user_id == ctx.user.id,
        )
    )
    return [_public(row) for row in q.scalars().all()]


@router.post("/api/v1/user-providers")
async def create_user_provider(
    body: UserProviderIn,
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict:
    _validate_url(body.base_url, body.allow_lan)
    if body.kind not in {"openai_compatible", "lan", "self_hosted"}:
        raise HTTPException(400, "unsupported_kind")
    blob = encrypt_token_blob({"api_key": body.api_key}) if body.api_key else ""
    row = UserProvider(
        hub_id=ctx.hub_id,
        user_id=ctx.user.id,
        name=body.name.strip(),
        kind=body.kind,
        base_url=body.base_url.strip(),
        models=list(body.models or []),
        secret_blob=blob,
        allow_lan=bool(body.allow_lan),
        enabled=bool(body.enabled),
    )
    session.add(row)
    await write_audit(
        session,
        hub_id=ctx.hub_id,
        user_id=ctx.user.id,
        action="user_provider.create",
        resource=body.name,
        details={"kind": body.kind, "allow_lan": body.allow_lan},
    )
    await session.commit()
    await session.refresh(row)
    return _public(row)


@router.delete("/api/v1/user-providers/{provider_id}")
async def delete_user_provider(
    provider_id: uuid.UUID,
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict:
    row = await session.get(UserProvider, provider_id)
    if not row or row.hub_id != ctx.hub_id or row.user_id != ctx.user.id:
        raise HTTPException(404, "provider_not_found")
    await session.delete(row)
    await write_audit(
        session,
        hub_id=ctx.hub_id,
        user_id=ctx.user.id,
        action="user_provider.delete",
        resource=str(provider_id),
    )
    await session.commit()
    return {"ok": True, "id": str(provider_id)}
