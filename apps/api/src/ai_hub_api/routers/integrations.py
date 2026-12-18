"""Integration connectors API — OAuth, ops, webhooks. Tokens never returned."""

from __future__ import annotations

import json
import os
import uuid

from ai_hub_core.models import Role
from ai_hub_integrations.connection_service import ConnectionService
from ai_hub_integrations.registry import catalog_with_gaps, list_connectors
from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from ai_hub_api.deps import AuthContext, get_current_user, get_db

router = APIRouter(tags=["integrations"])


class OAuthStartIn(BaseModel):
    provider: str
    redirect_uri: str
    scopes: list[str] | None = None
    project_id: uuid.UUID | None = None


class OAuthCallbackIn(BaseModel):
    state: str
    code: str
    meta: dict | None = None


class ExecuteIn(BaseModel):
    op: str
    args: dict = Field(default_factory=dict)
    approved: bool = False


class ConsentIn(BaseModel):
    transcript_consent: bool


@router.get("/api/v1/integrations/connectors")
async def connectors_catalog(
    ctx: AuthContext = Depends(get_current_user),
    full: bool = Query(False, description="Include not_shipped gaps + policy"),
) -> list[dict] | dict:
    _ = ctx
    mock = os.getenv("AIHUB_INTEGRATIONS_MOCK", "").lower() in {"1", "true", "yes"}
    if full:
        return catalog_with_gaps(mock=mock or None)
    return list_connectors(mock=mock or None)


@router.get("/api/v1/integrations/connections")
async def list_connections(
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> list[dict]:
    svc = ConnectionService(session, ctx.hub_id, ctx.user.id)
    return await svc.list_connections()


@router.post("/api/v1/integrations/oauth/start")
async def oauth_start(
    body: OAuthStartIn,
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict:
    if ctx.role == Role.VIEWER:
        raise HTTPException(403, "Viewers cannot connect integrations")
    svc = ConnectionService(session, ctx.hub_id, ctx.user.id)
    try:
        out = await svc.start_oauth(
            provider=body.provider,
            redirect_uri=body.redirect_uri,
            scopes=body.scopes,
            project_id=body.project_id,
        )
        await session.commit()
        return out
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc


@router.post("/api/v1/integrations/oauth/callback")
async def oauth_callback(
    body: OAuthCallbackIn,
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict:
    svc = ConnectionService(session, ctx.hub_id, ctx.user.id)
    try:
        out = await svc.complete_oauth(state=body.state, code=body.code, meta=body.meta)
        await session.commit()
        return out
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/api/v1/integrations/connections/{connection_id}/revoke")
async def revoke_connection(
    connection_id: uuid.UUID,
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict:
    svc = ConnectionService(session, ctx.hub_id, ctx.user.id)
    try:
        out = await svc.revoke(connection_id)
        await session.commit()
        return out
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc


@router.post("/api/v1/integrations/connections/{connection_id}/diagnostics")
async def connection_diagnostics(
    connection_id: uuid.UUID,
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict:
    """Health + permission test + sync cursors — never returns tokens."""
    svc = ConnectionService(session, ctx.hub_id, ctx.user.id)
    try:
        out = await svc.diagnostics(connection_id)
        await session.commit()
        return out
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc


@router.patch("/api/v1/integrations/connections/{connection_id}/consent")
async def set_meeting_consent(
    connection_id: uuid.UUID,
    body: ConsentIn,
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict:
    """Explicit transcript consent — separate from calendar OAuth."""
    svc = ConnectionService(session, ctx.hub_id, ctx.user.id)
    row = await svc.get(connection_id)
    if not row:
        raise HTTPException(404, "connection_not_found")
    if row.provider != "meeting":
        raise HTTPException(400, "consent_only_for_meeting_connector")
    meta = dict(row.meta or {})
    meta["transcript_consent"] = bool(body.transcript_consent)
    row.meta = meta
    await session.commit()
    return svc._public(row)


@router.post("/api/v1/integrations/connections/{connection_id}/execute")
async def execute_op(
    connection_id: uuid.UUID,
    body: ExecuteIn,
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict:
    if ctx.role == Role.VIEWER and body.approved:
        raise HTTPException(403, "Viewers cannot approve external writes")
    svc = ConnectionService(session, ctx.hub_id, ctx.user.id)
    result = await svc.execute(
        connection_id, body.op, body.args, approved=body.approved and ctx.role != Role.VIEWER
    )
    await session.commit()
    return {
        "ok": result.ok,
        "data": result.data,
        "error": result.error,
        "requires_approval": result.requires_approval,
        "rate_limited": result.rate_limited,
        "retry_after_sec": result.retry_after_sec,
        "reauth_required": result.reauth_required,
        "idempotency_key": result.idempotency_key,
    }


@router.post("/api/v1/integrations/webhooks/{provider}")
async def inbound_webhook(
    provider: str,
    request: Request,
    session: AsyncSession = Depends(get_db),
    x_hub_signature_256: str | None = Header(None, alias="X-Hub-Signature-256"),
    x_github_delivery: str | None = Header(None, alias="X-GitHub-Delivery"),
    x_github_event: str | None = Header(None, alias="X-GitHub-Event"),
    linear_signature: str | None = Header(None, alias="Linear-Signature"),
    connection_id: uuid.UUID | None = Query(None),
    hub_user_id: uuid.UUID | None = Query(None, description="Owner user for task intake (required)"),
) -> dict:
    """Public webhook endpoint — signature required. Map delivery → hub user via query for v1."""
    if hub_user_id is None:
        raise HTTPException(400, "hub_user_id query required for webhook routing (v1)")
    body = await request.body()
    headers = {k: v for k, v in request.headers.items()}
    if x_hub_signature_256:
        headers["X-Hub-Signature-256"] = x_hub_signature_256
    if x_github_delivery:
        headers["X-GitHub-Delivery"] = x_github_delivery
    if linear_signature:
        headers["Linear-Signature"] = linear_signature
    try:
        payload = json.loads(body.decode("utf-8") or "{}")
    except json.JSONDecodeError as exc:
        raise HTTPException(400, "invalid_json") from exc
    event_type = x_github_event or str(payload.get("type") or payload.get("action") or "unknown")
    secret = os.getenv(f"{provider.upper()}_WEBHOOK_SECRET") or os.getenv("INTEGRATION_WEBHOOK_SECRET") or "mock"
    # Resolve hub from settings
    from ai_hub_core.config import get_settings

    settings = get_settings()
    svc = ConnectionService(session, settings.hub_id, hub_user_id)
    out = await svc.ingest_webhook(
        provider=provider,
        headers=headers,
        body=body,
        event_type=event_type,
        payload=payload if isinstance(payload, dict) else {},
        webhook_secret=secret,
        connection_id=connection_id,
    )
    if not out.get("ok") and out.get("error") == "invalid_signature":
        raise HTTPException(401, "invalid_signature")
    await session.commit()
    return out
