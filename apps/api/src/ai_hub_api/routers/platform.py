from __future__ import annotations

from typing import Any

from ai_hub_agents.sandbox import policy_from_env
from ai_hub_core.config import Settings, get_settings
from ai_hub_llm.providers import list_providers_status
from ai_hub_llm.router import ModelRouter
from fastapi import APIRouter, Depends, Query, Response

from ai_hub_api.deps import AuthContext, get_current_user

router = APIRouter(tags=["platform"])

_METRICS: dict[str, int] = {"http_requests": 0}


@router.get("/api/v1/providers")
async def providers(
    _ctx: AuthContext = Depends(get_current_user),
    include_unconfigured: bool = Query(True),
) -> list[dict]:
    """Per-provider actual support/configuration — never reveals API keys."""
    return list_providers_status(include_unconfigured=include_unconfigured)


@router.get("/api/v1/llm/routing/plan")
async def llm_routing_plan(
    _ctx: AuthContext = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
    session_mode: str = Query("ask"),
    tier: str | None = Query(None),
    tools: bool = Query(False),
    vision: bool = Query(False),
    prefer_local: bool = Query(False),
) -> dict:
    """Inspectable routing decision (no network call)."""
    req: list[str] = []
    if tools:
        req.append("tools")
    if vision:
        req.append("vision")
    if prefer_local:
        req.append("privacy_local")
    router = ModelRouter(settings)
    return router.plan_routing(
        session_mode=session_mode,
        tier=tier,
        required_capabilities=req or None,
        prefer_local=prefer_local,
    )


@router.get("/api/v1/sandbox/policy")
async def sandbox_policy(_ctx: AuthContext = Depends(get_current_user)) -> dict[str, Any]:
    return policy_from_env().__dict__


@router.get("/metrics")
async def prometheus_metrics() -> Response:
    """Minimal Prometheus text exposition."""
    lines = [
        "# HELP aihub_http_requests_total Counter of requests observed by app",
        "# TYPE aihub_http_requests_total counter",
        f"aihub_http_requests_total {_METRICS.get('http_requests', 0)}",
        "# HELP aihub_up 1 if process is up",
        "# TYPE aihub_up gauge",
        "aihub_up 1",
    ]
    return Response("\n".join(lines) + "\n", media_type="text/plain; version=0.0.4")
