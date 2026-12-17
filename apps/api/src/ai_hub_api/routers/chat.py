from __future__ import annotations

from ai_hub_core.config import Settings, get_settings
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from ai_hub_api.deps import AuthContext, get_current_user, get_db
from ai_hub_api.schemas import ChatRequest, ChatResponse
from ai_hub_api.services.chat import chat as run_chat

router = APIRouter(tags=["chat"])


@router.post("/api/v1/chat", response_model=ChatResponse)
async def chat(
    body: ChatRequest,
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ChatResponse:
    return await run_chat(body, ctx=ctx, session=session, settings=settings)
