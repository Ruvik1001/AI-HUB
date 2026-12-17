"""Project intelligence — honest status until full indexer worker ships."""

from __future__ import annotations

import uuid
from typing import Any

from ai_hub_core.models import Project

from ai_hub_projects.service import ProjectService


async def request_index(svc: ProjectService, project_id: uuid.UUID) -> dict[str, Any]:
    p = await svc.get(project_id)
    if not p:
        return {"ok": False, "error": "not_found"}
    if p.mode != "remote":
        return {
            "ok": False,
            "status": "unsupported",
            "error": "local_projects_use_device_bridge",
            "project_id": str(p.id),
        }
    meta = dict(p.meta or {})
    meta["index_status"] = "queued"
    meta["indexed"] = False
    meta["index_note"] = "Indexer worker not fully implemented; status is honest queued"
    p.meta = meta
    await svc.session.flush()
    return {
        "ok": True,
        "status": "queued",
        "project_id": str(p.id),
        "runtime": "partial",
    }


def architecture_stub(project: Project) -> dict[str, Any]:
    return {
        "project_id": str(project.id),
        "mode": project.mode,
        "languages": [],
        "entrypoints": [],
        "status": "unimplemented",
        "note": "Full AST/tree-sitter index is Phase Coding; use local_grep/glob via bridge",
    }
