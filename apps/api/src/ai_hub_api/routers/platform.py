from __future__ import annotations

from typing import Any

from ai_hub_agents.sandbox import policy_from_env
from ai_hub_llm.providers import list_providers
from fastapi import APIRouter, Depends, Response

from ai_hub_api.deps import AuthContext, get_current_user

router = APIRouter(tags=["platform"])

_METRICS: dict[str, int] = {"http_requests": 0}


@router.get("/api/v1/providers")
async def providers(_ctx: AuthContext = Depends(get_current_user)) -> list[dict]:
    return list_providers()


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
