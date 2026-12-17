from __future__ import annotations

from datetime import UTC, datetime, timedelta

from ai_hub_core.audit import write_audit
from ai_hub_core.auth import verify_password
from ai_hub_core.config import Settings, get_settings
from ai_hub_core.tenancy import can_enable_operator_mode
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from ai_hub_api.deps import AuthContext, get_current_user, get_db
from ai_hub_api.schemas import (
    OperatorEnable,
)

router = APIRouter(tags=['operator'])

@router.post("/api/v1/operator/enable")
async def operator_enable(
    body: OperatorEnable,
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    hub = settings.load_hub_config()
    if not can_enable_operator_mode(
        role=ctx.role.value,
        hub_mode=hub.mode,
        allowed_roles=hub.operator_roles,
    ):
        raise HTTPException(403, f"Operator Mode not allowed for role={ctx.role.value}")
    if not verify_password(body.password, ctx.user.password_hash):
        raise HTTPException(401, "Re-auth failed")
    ctx.user.operator_mode_enabled = True
    ctx.user.operator_mode_until = datetime.now(UTC) + timedelta(minutes=body.ttl_minutes)
    await write_audit(
        session,
        hub_id=ctx.hub_id,
        user_id=ctx.user.id,
        action="operator.enable",
        details={"ttl_minutes": body.ttl_minutes},
    )
    await session.commit()
    return {"enabled": True, "until": ctx.user.operator_mode_until.isoformat()}


@router.post("/api/v1/operator/disable")
async def operator_disable(
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict:
    ctx.user.operator_mode_enabled = False
    ctx.user.operator_mode_until = None
    await write_audit(session, hub_id=ctx.hub_id, user_id=ctx.user.id, action="operator.disable")
    await session.commit()
    return {"enabled": False}


