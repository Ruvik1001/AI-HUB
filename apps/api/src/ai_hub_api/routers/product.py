"""Product honesty + dashboard aggregates for the Web shell."""

from __future__ import annotations

import os
from typing import Any

from ai_hub_agents.sandbox import policy_from_env
from ai_hub_core.config import Settings, get_settings
from ai_hub_core.models import Conversation, Project, Task
from ai_hub_core.redis_store import get_redis
from ai_hub_llm.providers import list_providers_status
from ai_hub_llm.router import BudgetGuard, UsageLedger
from ai_hub_mcp_manager.capabilities import mcp_capability_detail, mcp_capability_report
from ai_hub_tasks.service import TaskStatus
from fastapi import APIRouter, Depends
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from ai_hub_api.deps import AuthContext, get_current_user, get_db

router = APIRouter(tags=["product"])


def _cap(status: str, *, label: str, detail: str = "") -> dict[str, str]:
    return {"status": status, "label": label, "detail": detail}


def _artifact_cap() -> dict[str, Any]:
    try:
        from ai_hub_artifact_factory.capabilities import artifact_capability_report

        rep = artifact_capability_report()
        return {
            "status": rep.get("status", "beta"),
            "label": rep.get("label", "Artifact Factory"),
            "detail": rep.get("detail", ""),
            "visual_qa": rep.get("visual_qa", "not_ready"),
            "visual_qa_ready_claim_allowed": bool(rep.get("visual_qa_ready_claim_allowed")),
            "libreoffice_available": bool(rep.get("libreoffice_available")),
        }
    except Exception:  # noqa: BLE001
        return _cap(
            "beta",
            label="Artifact Factory",
            detail="DOCX/PPTX structural QA; visual_check_not_performed until LibreOffice",
        )


@router.get("/api/v1/product/capabilities")
async def product_capabilities(
    _ctx: AuthContext = Depends(get_current_user),
) -> dict[str, Any]:
    """Honest feature statuses for UI badges — never claim Ready without evidence."""
    redis_ok = get_redis() is not None
    sandbox = policy_from_env()
    llm_mock = os.getenv("LLM_MOCK", "").strip() in {"1", "true", "yes"}
    providers = list_providers_status(include_unconfigured=True)
    configured = [p for p in providers if p.get("configured") and p.get("adapter_ready")]
    any_provider = bool(configured) or llm_mock

    settings = get_settings()
    tenancy_detail = (
        f"mode={settings.hub_mode.value}; dedicated DB recommended; "
        "shared multi-tenant unsupported without lab override"
    )
    mcp_report = mcp_capability_report()
    from ai_hub_core.contracts.hub_ide import capabilities_contract_block
    from ai_hub_core.version import product_version

    version = product_version()
    return {
        "version": version,
        "contract": capabilities_contract_block(product_version=version),
        "mcp": mcp_report,
        "providers": providers,
        "llm_mock": llm_mock,
        "features": {
            "tenancy": _cap(
                "ready" if settings.hub_mode.value == "dedicated" else "unsupported",
                label="Tenant isolation",
                detail=tenancy_detail,
            ),
            "backup_restore": _cap(
                "beta",
                label="Backup / restore",
                detail="Encrypted dumps + drill harness; not production-ready until restore_drill PASS",
            ),
            "chat": _cap(
                "ready" if any_provider else "config_required",
                label="Chat",
                detail="Streaming not yet GA" if any_provider else "Connect an LLM provider key",
            ),
            "agents": _cap("ready", label="Agents"),
            "tasks": _cap(
                "ready" if redis_ok else "degraded",
                label="Tasks",
                detail="Redis/worker required for production queue" if not redis_ok else "",
            ),
            "projects": _cap("beta", label="Projects", detail="Indexer is structure-level"),
            "indexer": _cap("beta", label="Indexer", detail="Allowlisted clone + structure; no AST"),
            "mcp": _cap(
                "beta",
                label="MCP",
                detail=mcp_capability_detail(),
            ),
            "sandbox": _cap(
                "experimental" if sandbox.enabled else "disabled",
                label="Coding Sandbox",
                detail="Docker hardening unit-tested; e2e security not GA",
            ),
            "operator": _cap("beta", label="Operator", detail="Structured SSH; freeform gated"),
            "telegram": _cap(
                "beta" if os.getenv("TELEGRAM_BOT_TOKEN") else "config_required",
                label="Telegram",
            ),
            "vscode": _cap(
                "beta",
                label="VS Code",
                detail="Typed local_exec; production denies free-form shell; agent staging under .aihub/",
            ),
            "local_execution": _cap(
                "beta",
                label="Local execution",
                detail="Argv catalog + scrubbed env; no arbitrary host shell in production profile",
            ),
            "usage": _cap("ready", label="Usage & budgets"),
            "memory": _cap("beta", label="Memory"),
            "skills": _cap("beta", label="Skills"),
            "artifacts": _artifact_cap(),
            "integrations": _cap(
                "beta",
                label="Integrations",
                detail=(
                    "GitHub beta (mock E2E); Linear/Calendar/Meeting experimental mock; "
                    "Telegram notify channel; GitLab/Jira/Slack/email/MS Graph not shipped; "
                    "live OAuth E2E NOT RUN"
                ),
            ),
            "ops": _cap(
                "beta",
                label="Ops / Incidents",
                detail=(
                    "PG-persisted incidents + durable dedup; L0–L4 policy outside model; "
                    "runbooks simulated; live Sentry/Alertmanager + multi-process chaos NOT RUN"
                ),
            ),
            "models": _cap(
                "config_required" if not any_provider else "beta",
                label="Models",
                detail=(
                    "LLM_MOCK=1 (not production evidence)"
                    if llm_mock and not configured
                    else (
                        f"{len(configured)} adapter-ready provider(s)"
                        if configured
                        else "Connect RouterAI/QCode/OpenRouter keys; Anthropic native not wired"
                    )
                ),
            ),
        },
        "runtime": {
            "redis": "ok" if redis_ok else "unavailable",
            "llm_mock": llm_mock,
            "sandbox_enabled": sandbox.enabled,
            "inline_tasks_allowed": os.getenv("AIHUB_ALLOW_INLINE_TASKS", "").strip()
            in {"1", "true", "yes"},
            "providers_configured": len(configured),
        },
        "degradation": {
            "mcp_unavailable": "chat_continues_without_tools",
            "redis_unavailable": "background_enqueue_degraded_pg_tasks_retained",
            "worker_pool_mismatch": "rejected_wrong_pool_task_remains_queued",
            "note": "See docs/engineering/FAILURE_DOMAINS.md — live chaos drills often NOT RUN",
        },
    }


@router.get("/api/v1/product/dashboard")
async def product_dashboard(
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    hub = settings.load_hub_config()
    guard = BudgetGuard(UsageLedger(session, ctx.hub_id), hub.budgets)
    usage = await guard.usage_summary(ctx.user.id)

    tasks = list(
        (
            await session.execute(
                select(Task)
                .where(Task.hub_id == ctx.hub_id, Task.user_id == ctx.user.id)
                .order_by(desc(Task.updated_at))
                .limit(20)
            )
        )
        .scalars()
        .all()
    )
    projects = list(
        (
            await session.execute(
                select(Project)
                .where(Project.hub_id == ctx.hub_id, Project.owner_user_id == ctx.user.id)
                .order_by(desc(Project.created_at))
                .limit(8)
            )
        )
        .scalars()
        .all()
    )
    convs = list(
        (
            await session.execute(
                select(Conversation)
                .where(Conversation.hub_id == ctx.hub_id, Conversation.user_id == ctx.user.id)
                .order_by(desc(Conversation.updated_at))
                .limit(8)
            )
        )
        .scalars()
        .all()
    )

    active = [
        t
        for t in tasks
        if t.status
        in {
            TaskStatus.RUNNING.value,
            TaskStatus.QUEUED.value,
            TaskStatus.PENDING.value,
            TaskStatus.RETRY.value,
            TaskStatus.WAITING_APPROVAL.value,
            TaskStatus.WAITING_CONFIRMATION.value,
        }
    ]
    waiting = [
        t
        for t in tasks
        if t.status
        in {TaskStatus.WAITING_CONFIRMATION.value, TaskStatus.WAITING_APPROVAL.value}
    ]
    done = [t for t in tasks if t.status == TaskStatus.COMPLETED.value][:5]

    redis_ok = get_redis() is not None
    return {
        "hub_id": ctx.hub_id,
        "usage": usage,
        "hub_health": {
            "redis": "ok" if redis_ok else "unavailable",
            "status": "ok" if redis_ok else "degraded",
        },
        "projects": [
            {
                "id": str(p.id),
                "name": p.name,
                "mode": p.mode,
                "indexed": bool((p.meta or {}).get("indexed")),
                "index_status": (p.meta or {}).get("index_status"),
            }
            for p in projects
        ],
        "conversations": [
            {
                "id": str(c.id),
                "title": c.title,
                "session_mode": c.session_mode,
                "model_tier": c.model_tier,
            }
            for c in convs
        ],
        "active_tasks": [
            {"id": str(t.id), "title": t.title, "status": t.status, "agent_id": t.agent_id}
            for t in active[:8]
        ],
        "waiting_confirmation": [
            {"id": str(t.id), "title": t.title, "status": t.status} for t in waiting[:8]
        ],
        "recent_completed": [
            {"id": str(t.id), "title": t.title, "status": t.status} for t in done
        ],
    }
