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


@router.get("/api/v1/hub/active")
async def hub_active(ctx: AuthContext = Depends(get_current_user)) -> dict:
    """List in-flight requests for this user (owner/admin see hub-wide)."""
    from ai_hub_core.hub_control import HUB_CONTROL
    from ai_hub_core.models import Role

    items = HUB_CONTROL.list_active(hub_id=ctx.hub_id)
    if ctx.user.role not in {Role.OWNER, Role.ADMIN}:
        items = [x for x in items if x.get("user_id") == str(ctx.user.id)]
    return {"ok": True, "active": items}


@router.post("/api/v1/hub/abort")
async def hub_abort(
    body: dict | None = None,
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict:
    """Abort own in-flight chat (or specific id). Owner/admin may abort any/all."""
    from ai_hub_core.hub_control import HUB_CONTROL
    from ai_hub_core.models import Role

    body = body or {}
    target = str(body.get("request_id") or body.get("id") or "mine").strip().lower()
    is_admin = ctx.user.role in {Role.OWNER, Role.ADMIN}

    if target in {"all", "*"}:
        if not is_admin:
            raise HTTPException(403, "Only owner/admin can abort all")
        out = HUB_CONTROL.abort_all(hub_id=ctx.hub_id)
        await write_audit(
            session,
            hub_id=ctx.hub_id,
            user_id=ctx.user.id,
            action="hub.abort_all",
            details={"count": out.get("count")},
        )
        await session.commit()
        return out

    if target in {"mine", "me", ""}:
        mine = [
            x
            for x in HUB_CONTROL.list_active(hub_id=ctx.hub_id)
            if x.get("user_id") == str(ctx.user.id)
        ]
        results = [HUB_CONTROL.abort(str(x["id"])) for x in mine]
        await write_audit(
            session,
            hub_id=ctx.hub_id,
            user_id=ctx.user.id,
            action="hub.abort_mine",
            details={"count": len(results)},
        )
        await session.commit()
        return {"ok": True, "count": len(results), "results": results}

    req = HUB_CONTROL.get(target)
    if not req:
        raise HTTPException(404, "request not found")
    if req.user_id != str(ctx.user.id) and not is_admin:
        raise HTTPException(403, "Not your request")
    out = HUB_CONTROL.abort(target)
    await write_audit(
        session,
        hub_id=ctx.hub_id,
        user_id=ctx.user.id,
        action="hub.abort",
        details={"request_id": target},
    )
    await session.commit()
    return out


