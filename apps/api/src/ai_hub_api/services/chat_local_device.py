"""Chat turn routed to a user-owned paired Local Runtime node."""

from __future__ import annotations

import asyncio

from ai_hub_agents.device_gateway.gateway import get_gateway
from ai_hub_channels.continuum import ConversationService
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from ai_hub_api.deps import AuthContext
from ai_hub_api.schemas import ChatRequest, ChatResponse
from ai_hub_api.services.text_safety import redact_inline_secrets

_WAIT_SEC = 90.0
_POLL_SEC = 0.25


async def chat_with_local_device(
    body: ChatRequest,
    *,
    ctx: AuthContext,
    session: AsyncSession,
) -> ChatResponse:
    device_id = str(body.local_device_id or "").strip()
    if not device_id:
        raise HTTPException(400, "local_device_id_required")
    gw = get_gateway()
    owned = {
        str(row.get("device_id") or ""): row
        for row in gw.list_devices(hub_id=ctx.hub_id, user_id=str(ctx.user.id))
    }
    if device_id not in owned:
        raise HTTPException(404, "local_device_not_found")
    conv_svc = ConversationService(session, ctx.hub_id, ctx.user.id)
    if body.conversation_id:
        conv = await conv_svc.get(body.conversation_id)
        if not conv:
            raise HTTPException(404, "Conversation not found")
    else:
        conv = await conv_svc.continuum_for_user()
        if not conv:
            conv = await conv_svc.create(
                session_mode=body.session_mode or ctx.user.default_session_mode,
                channel=body.channel,
                sticky=True,
            )
    user_text = redact_inline_secrets(body.message or "")
    await conv_svc.add_message(conv.id, role="user", content=user_text, channel=body.channel)
    model_hint = (body.local_model or "").strip() or None
    enq = gw.enqueue_inference(
        hub_id=ctx.hub_id,
        user_id=str(ctx.user.id),
        payload={
            "messages": [{"role": "user", "content": user_text}],
            "model_hint": model_hint,
            "owner_initiated": True,
            "tools_forbidden": True,
            "shell_forbidden": True,
        },
        preferred_device_id=device_id,
        task_type="owner_chat",
    )
    job_id = str((enq.get("job") or {}).get("job_id") or "")
    if not job_id:
        raise HTTPException(500, "local_device_enqueue_failed")
    deadline = asyncio.get_event_loop().time() + _WAIT_SEC
    done = None
    while asyncio.get_event_loop().time() < deadline:
        done = gw.completed(job_id)
        if done:
            break
        await asyncio.sleep(_POLL_SEC)
    if not done:
        gw.cancel(job_id, hub_id=ctx.hub_id, user_id=str(ctx.user.id))
        raise HTTPException(504, "local_device_timeout")
    result = done.get("result") if isinstance(done.get("result"), dict) else {}
    if result.get("error"):
        raise HTTPException(502, str(result.get("error")))
    reply = str(result.get("content") or "")
    await conv_svc.add_message(
        conv.id,
        role="assistant",
        content=reply,
        channel=body.channel,
        meta={"provider": f"local:{device_id}", "model": model_hint or result.get("model")},
    )
    await session.commit()
    return ChatResponse(
        conversation_id=conv.id,
        reply=reply,
        agent_id=None,
        session_mode=body.session_mode or conv.session_mode,
        model=str(model_hint or result.get("model") or "local"),
        tier="local",
        cost_usd=0.0,
        mocked=False,
        provider=f"local:{device_id}",
    )
