"""User model/thinking preferences + file uploads (Web / VS Code)."""

from __future__ import annotations

import base64
import uuid

from ai_hub_agents.files_store import load_bytes, save_upload_for_llm
from ai_hub_api.deps import AuthContext, get_current_user, get_db
from ai_hub_core.config import Settings, get_settings
from ai_hub_llm.prefs import VALID_THINKING, VALID_TIERS
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter(tags=["prefs", "files"])


class PrefsUpdate(BaseModel):
    preferred_model_tier: str | None = None
    thinking_level: str | None = None
    default_session_mode: str | None = None
    voice_reply_mode: str | None = None


class FileUploadIn(BaseModel):
    filename: str = "upload.bin"
    content_type: str = "application/octet-stream"
    # one of:
    content_base64: str | None = None
    content_hex: str | None = None


@router.get("/api/v1/me/prefs")
async def get_prefs(ctx: AuthContext = Depends(get_current_user)) -> dict:
    u = ctx.user
    return {
        "preferred_model_tier": getattr(u, "preferred_model_tier", None) or "auto",
        "thinking_level": getattr(u, "thinking_level", None) or "auto",
        "default_session_mode": u.default_session_mode or "ask",
        "voice_reply_mode": getattr(u, "voice_reply_mode", None) or "mirror",
        "operator_mode_enabled": bool(u.operator_mode_enabled),
        "active_conversation_id": str(u.active_conversation_id)
        if getattr(u, "active_conversation_id", None)
        else None,
    }


@router.put("/api/v1/me/prefs")
async def put_prefs(
    body: PrefsUpdate,
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict:
    u = ctx.user
    if body.preferred_model_tier is not None:
        pref = body.preferred_model_tier.lower()
        if pref not in VALID_TIERS:
            raise HTTPException(400, "preferred_model_tier must be auto|nano|cheap|standard|strong")
        u.preferred_model_tier = pref
    if body.thinking_level is not None:
        level = body.thinking_level.lower()
        if level not in VALID_THINKING:
            raise HTTPException(400, "thinking_level must be auto|minimal|low|medium|high")
        u.thinking_level = level
    if body.default_session_mode is not None:
        mode = body.default_session_mode.lower()
        if mode not in {"ask", "plan", "agent", "debug", "multitask"}:
            raise HTTPException(400, "invalid session mode")
        u.default_session_mode = mode
    if body.voice_reply_mode is not None:
        vm = body.voice_reply_mode.lower()
        if vm not in {"off", "on", "mirror"}:
            raise HTTPException(400, "voice_reply_mode must be off|on|mirror")
        u.voice_reply_mode = vm
    await session.commit()
    return await get_prefs(ctx)


@router.post("/api/v1/files/upload")
async def upload_file(
    body: FileUploadIn,
    ctx: AuthContext = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> dict:
    raw = b""
    if body.content_hex:
        try:
            raw = bytes.fromhex(body.content_hex)
        except ValueError as exc:
            raise HTTPException(400, "content_hex invalid") from exc
    elif body.content_base64:
        try:
            raw = base64.b64decode(body.content_base64)
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(400, "content_base64 invalid") from exc
    else:
        raise HTTPException(400, "content_base64 or content_hex required")
    if not raw:
        raise HTTPException(400, "empty file")
    if len(raw) > 12_000_000:
        raise HTTPException(413, "file too large (max 12MB)")

    stored = save_upload_for_llm(
        hub_id=settings.hub_id,
        user_id=str(ctx.user.id),
        data=raw,
        filename=body.filename,
        content_type=body.content_type,
        source="web_upload",
    )
    original = stored["original"]
    md = stored.get("md")
    return {
        "file_id": original["id"],
        "filename": original["filename"],
        "content_type": original["content_type"],
        "size": original["size"],
        "md_file_id": md["id"] if md else None,
        "md_filename": md["filename"] if md else None,
        "convert": stored.get("convert"),
        "preview": (stored.get("markdown_preview") or "")[:2000],
    }


@router.get("/api/v1/files/{file_id}")
async def get_file_meta(
    file_id: str,
    ctx: AuthContext = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> dict:
    packed = load_bytes(settings.hub_id, str(ctx.user.id), file_id)
    if not packed:
        raise HTTPException(404, "file not found")
    meta, _ = packed
    return meta
