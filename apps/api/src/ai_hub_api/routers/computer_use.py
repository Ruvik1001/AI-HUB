from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from ai_hub_core.audit import write_audit
from ai_hub_core.models import ComputerUseGrant
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ai_hub_api.deps import AuthContext, get_current_user, get_db

router = APIRouter(tags=["computer-use"])

_TOOLS = (
    "screenshot",
    "click",
    "move",
    "type",
    "key",
    "scroll",
    "list_windows",
)


class GrantIn(BaseModel):
    device_id: str = ""
    allowlist: list[str] = Field(default_factory=list)
    ttl_hours: int = Field(default=8, ge=1, le=72)
    consent: bool = False


def _public(row: ComputerUseGrant) -> dict:
    return {
        "id": str(row.id),
        "device_id": row.device_id,
        "enabled": bool(row.enabled) and row.revoked_at is None,
        "allowlist": list(row.allowlist or []),
        "expires_at": row.expires_at.isoformat() if row.expires_at else None,
        "tools": list(_TOOLS),
        "execution": "workstation",
        "default": "off",
    }


@router.get("/api/v1/computer-use/grants")
async def list_grants(
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> list[dict]:
    q = await session.execute(
        select(ComputerUseGrant).where(
            ComputerUseGrant.hub_id == ctx.hub_id,
            ComputerUseGrant.user_id == ctx.user.id,
        )
    )
    return [_public(row) for row in q.scalars().all()]


@router.post("/api/v1/computer-use/grants")
async def create_grant(
    body: GrantIn,
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict:
    if not body.consent:
        raise HTTPException(400, "consent_required")
    if not body.allowlist:
        raise HTTPException(400, "allowlist_required")
    row = ComputerUseGrant(
        hub_id=ctx.hub_id,
        user_id=ctx.user.id,
        device_id=body.device_id.strip(),
        enabled=True,
        allowlist=[str(x) for x in body.allowlist][:32],
        expires_at=datetime.now(UTC) + timedelta(hours=body.ttl_hours),
    )
    session.add(row)
    await write_audit(
        session,
        hub_id=ctx.hub_id,
        user_id=ctx.user.id,
        action="computer_use.grant",
        resource=body.device_id or "local",
        details={"allowlist": row.allowlist, "ttl_hours": body.ttl_hours},
    )
    await session.commit()
    await session.refresh(row)
    return _public(row)


@router.post("/api/v1/computer-use/grants/{grant_id}/revoke")
async def revoke_grant(
    grant_id: uuid.UUID,
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict:
    row = await session.get(ComputerUseGrant, grant_id)
    if not row or row.hub_id != ctx.hub_id or row.user_id != ctx.user.id:
        raise HTTPException(404, "grant_not_found")
    row.enabled = False
    row.revoked_at = datetime.now(UTC)
    await write_audit(
        session,
        hub_id=ctx.hub_id,
        user_id=ctx.user.id,
        action="computer_use.revoke",
        resource=str(grant_id),
    )
    await session.commit()
    return _public(row)


@router.get("/api/v1/computer-use/policy")
async def computer_use_policy(_ctx: AuthContext = Depends(get_current_user)) -> dict:
    return {
        "enabled_by_default": False,
        "runs_inside_api": False,
        "tools": list(_TOOLS),
        "requires_consent": True,
        "requires_allowlist": True,
        "audit": True,
        "kill_switch": True,
    }
