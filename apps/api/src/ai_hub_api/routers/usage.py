from __future__ import annotations

import csv
import io
import os
from datetime import UTC, datetime, timedelta

from ai_hub_core.config import Settings, get_settings
from ai_hub_core.models import Role, UsageRecord
from ai_hub_llm.router import BudgetGuard, UsageLedger, fetch_provider_balances
from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ai_hub_api.deps import AuthContext, get_current_user, get_db

router = APIRouter(tags=['usage'])

@router.get("/api/v1/usage/summary")
async def usage_summary(
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    hub = settings.load_hub_config()
    guard = BudgetGuard(UsageLedger(session, ctx.hub_id), hub.budgets)
    return await guard.usage_summary(ctx.user.id)


@router.get("/api/v1/providers/balances")
async def providers_balances(
    settings: Settings = Depends(get_settings),
    x_bot_secret: str | None = Header(default=None),
    authorization: str | None = Header(default=None),
) -> dict:
    """RouterAI credits + QCode status. Auth: JWT Bearer or bot secret."""
    expected = os.getenv("INTERNAL_BOT_SECRET", "dev-bot-secret")
    ok = x_bot_secret == expected
    if not ok and authorization and authorization.lower().startswith("bearer "):
        from ai_hub_core.auth import decode_token

        try:
            decode_token(settings, authorization.split(" ", 1)[1])
            ok = True
        except ValueError:
            ok = False
    if not ok:
        raise HTTPException(401, "Not authenticated")
    return await fetch_provider_balances(settings)


@router.get("/api/v1/usage/export")
async def usage_export(
    fmt: str = Query("json", pattern="^(json|csv)$"),
    days: int = Query(30, ge=1, le=365),
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    since = datetime.now(UTC) - timedelta(days=days)
    q = select(UsageRecord).where(
        UsageRecord.hub_id == ctx.hub_id,
        UsageRecord.created_at >= since,
    )
    # Members only see own usage; owner/admin see hub
    if ctx.role in (Role.MEMBER, Role.VIEWER):
        q = q.where(UsageRecord.user_id == ctx.user.id)
    result = await session.execute(q.order_by(UsageRecord.created_at.desc()))
    rows = list(result.scalars().all())
    payload = [
        {
            "id": str(r.id),
            "user_id": str(r.user_id),
            "model": r.model,
            "tier": r.tier,
            "session_mode": r.session_mode,
            "agent_id": r.agent_id,
            "prompt_tokens": r.prompt_tokens,
            "completion_tokens": r.completion_tokens,
            "cost_usd": r.cost_usd,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]
    if fmt == "json":
        return payload
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=list(payload[0].keys()) if payload else ["id"])
    writer.writeheader()
    for row in payload:
        writer.writerow(row)
    return Response(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=usage.csv"},
    )


