"""Chat turn against a per-user OpenAI-compatible provider."""

from __future__ import annotations

from ai_hub_channels.continuum import ConversationService
from ai_hub_core.models import UserProvider
from ai_hub_core.secret_box import decrypt_token_blob
from ai_hub_llm.user_provider import UserProviderError, complete_openai_compatible
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from ai_hub_api.deps import AuthContext
from ai_hub_api.schemas import ChatRequest, ChatResponse
from ai_hub_api.services.text_safety import redact_inline_secrets


async def chat_with_user_provider(
    body: ChatRequest,
    *,
    ctx: AuthContext,
    session: AsyncSession,
) -> ChatResponse:
    row = await session.get(UserProvider, body.user_provider_id)
    if not row or row.hub_id != ctx.hub_id or row.user_id != ctx.user.id or not row.enabled:
        raise HTTPException(404, "user_provider_not_found")
    api_key = ""
    if row.secret_blob:
        try:
            api_key = str(decrypt_token_blob(row.secret_blob).get("api_key") or "")
        except ValueError as exc:
            raise HTTPException(500, "user_provider_secret_unreadable") from exc
    model = (body.user_provider_model or "").strip()
    if not model:
        models = list(row.models or [])
        model = str(models[0]) if models else "default"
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
    try:
        result = await complete_openai_compatible(
            base_url=row.base_url,
            api_key=api_key,
            model=model,
            messages=[{"role": "user", "content": user_text}],
            allow_lan=bool(row.allow_lan),
        )
    except UserProviderError as exc:
        raise HTTPException(400, str(exc)) from exc
    reply = str(result.get("content") or "")
    await conv_svc.add_message(
        conv.id,
        role="assistant",
        content=reply,
        channel=body.channel,
        meta={"provider": f"user:{row.name}", "model": result.get("model")},
    )
    await session.commit()
    return ChatResponse(
        conversation_id=conv.id,
        reply=reply,
        agent_id=None,
        session_mode=body.session_mode or conv.session_mode,
        model=str(result.get("model") or model),
        tier="user",
        cost_usd=0.0,
        mocked=bool(result.get("mocked")),
        prompt_tokens=int(result.get("prompt_tokens") or 0),
        completion_tokens=int(result.get("completion_tokens") or 0),
        provider=f"user:{row.name}",
    )
