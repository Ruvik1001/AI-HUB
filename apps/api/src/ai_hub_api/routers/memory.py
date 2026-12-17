from __future__ import annotations

import uuid

from ai_hub_memory.service import MemoryService, WorkingProfile
from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.ext.asyncio import AsyncSession

from ai_hub_api.deps import AuthContext, get_current_user, get_db
from ai_hub_api.schemas import (
    MemoryUpsert,
    ProfileUpdate,
)

router = APIRouter(tags=['memory', 'profile'])

@router.post("/api/v1/memory")
async def memory_upsert(
    body: MemoryUpsert,
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict:
    svc = MemoryService(session, ctx.hub_id, ctx.user.id)
    item = await svc.upsert(scope=body.scope, content=body.content, key=body.key, project_id=body.project_id)
    await session.commit()
    return {"id": str(item.id), "scope": item.scope, "key": item.key}


@router.get("/api/v1/memory/search")
async def memory_search(
    q: str = Query(...),
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> list[dict]:
    svc = MemoryService(session, ctx.hub_id, ctx.user.id)
    items = await svc.search(q)
    return [{"id": str(i.id), "scope": i.scope, "key": i.key, "content": i.content} for i in items]


@router.delete("/api/v1/memory/{item_id}")
async def memory_forget(
    item_id: uuid.UUID,
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict:
    svc = MemoryService(session, ctx.hub_id, ctx.user.id)
    ok = await svc.forget(item_id)
    await session.commit()
    if not ok:
        raise HTTPException(404, "Not found")
    return {"forgotten": True}


@router.get("/api/v1/profile")
async def get_profile(
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict:
    svc = MemoryService(session, ctx.hub_id, ctx.user.id)
    profile = await svc.get_profile()
    return profile.__dict__


@router.put("/api/v1/profile")
async def put_profile(
    body: ProfileUpdate,
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict:
    svc = MemoryService(session, ctx.hub_id, ctx.user.id)
    profile = await svc.get_profile()
    for k, v in body.model_dump(exclude_none=True).items():
        setattr(profile, k, v)
    await svc.save_profile(profile)
    if body.default_session_mode:
        ctx.user.default_session_mode = body.default_session_mode
    await session.commit()
    return profile.__dict__


@router.get("/api/v1/profile/export")
async def export_profile(
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> Response:
    svc = MemoryService(session, ctx.hub_id, ctx.user.id)
    profile = await svc.get_profile()
    return Response(content=profile.to_yaml(), media_type="text/yaml")


@router.post("/api/v1/profile/import")
async def import_profile(
    raw: str,
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict:
    svc = MemoryService(session, ctx.hub_id, ctx.user.id)
    profile = WorkingProfile.from_yaml(raw)
    await svc.save_profile(profile)
    await session.commit()
    return profile.__dict__


