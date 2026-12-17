from __future__ import annotations

from typing import Any

from ai_hub_core.config import get_settings
from fastapi import APIRouter

router = APIRouter(tags=["health"])


@router.get("/health")
async def health() -> dict[str, Any]:
    settings = get_settings()
    return {
        "status": "ok",
        "service": "api",
        "version": "0.1.0",
        "hub_id": settings.hub_id,
    }
