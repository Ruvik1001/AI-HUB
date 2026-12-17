from __future__ import annotations

import uuid

from ai_hub_projects.service import ProjectService
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from ai_hub_api.deps import AuthContext, get_current_user, get_db
from ai_hub_api.schemas import (
    ProjectCreate,
)

router = APIRouter(tags=['projects'])

@router.post("/api/v1/projects")
async def create_project(
    body: ProjectCreate,
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict:
    svc = ProjectService(session, ctx.hub_id, ctx.user.id)
    if body.mode == "remote":
        if not body.git_url:
            raise HTTPException(400, "git_url required")
        p = await svc.create_remote(body.name, body.git_url)
    elif body.mode == "local":
        if not body.local_alias:
            raise HTTPException(400, "local_alias required")
        p = await svc.create_local(body.name, body.local_alias, body.upload_mode)
    else:
        raise HTTPException(400, "mode must be remote|local")
    await session.commit()
    return {
        "id": str(p.id),
        "name": p.name,
        "mode": p.mode,
        "git_url": p.git_url,
        "local_alias": p.local_alias,
        "meta": p.meta,
    }


@router.post("/api/v1/projects/{project_id}/index")
async def index_project(
    project_id: uuid.UUID,
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict:
    from ai_hub_projects.indexer import request_index

    svc = ProjectService(session, ctx.hub_id, ctx.user.id)
    out = await request_index(svc, project_id)
    if not out.get("ok") and out.get("error") == "not_found":
        raise HTTPException(404, "Project not found")
    await session.commit()
    return out


@router.get("/api/v1/projects")
async def list_projects(
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> list[dict]:
    svc = ProjectService(session, ctx.hub_id, ctx.user.id)
    items = await svc.list()
    return [
        {
            "id": str(p.id),
            "name": p.name,
            "mode": p.mode,
            "git_url": p.git_url,
            "local_alias": p.local_alias,
            "upload_mode": p.upload_mode,
            "meta": p.meta,
        }
        for p in items
    ]

