"""Normalize external items → Hub Tasks (idempotent by source provider/id)."""

from __future__ import annotations

import uuid
from typing import Any

from ai_hub_core.models import Task
from ai_hub_tasks.service import TaskService, TaskStatus
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ai_hub_integrations.contracts import NormalizedExternalItem
from ai_hub_integrations.webhook_security import idempotency_key_for_item

# Lifecycle steps stored in checkpoint.plan (durable across worker restarts)
DEFAULT_PLAN = [
    "intake",
    "normalize",
    "policy_allowlist",
    "clarify_acceptance",
    "plan",
    "approval",
    "checkout_pinned_sha",
    "isolated_execution",
    "tests_gate",
    "scans",
    "draft_pr_publish",
    "review",
    "merge_deploy_policy",  # always deny auto-merge/deploy by default
    "verification",
    "close",
]


async def intake_external_item(
    session: AsyncSession,
    *,
    hub_id: str,
    user_id: uuid.UUID,
    item: NormalizedExternalItem,
    connection_id: uuid.UUID | None = None,
) -> dict[str, Any]:
    key = idempotency_key_for_item(item.provider, item.external_id, item.kind)
    # Dedup: find existing task with same idempotency in checkpoint
    q = await session.execute(select(Task).where(Task.hub_id == hub_id, Task.user_id == user_id))
    for t in q.scalars().all():
        cp = t.checkpoint or {}
        src = cp.get("source") or {}
        if cp.get("idempotency_key") == key or (
            src.get("provider") == item.provider and src.get("external_id") == item.external_id
        ):
            return {
                "task_id": str(t.id),
                "deduped": True,
                "status": t.status,
                "idempotency_key": key,
            }

    needs_approval = item.risk in {"external_send", "production_change", "write_reversible"} and item.kind in {
        "pr",
        "issue",
    }
    # Read-only notifications: no write side-effect → no approval
    if item.kind in {"notification", "event"}:
        needs_approval = False

    # GitHub issues → real draft-PR workflow (not echo theater). Always require
    # human approval before opening a Draft PR; never auto-merge.
    handler = "echo"
    payload: dict[str, Any] = {
        "message": item.title,
        "body_preview": (item.body or "")[:500],
    }
    if item.provider == "github" and item.kind == "issue":
        repo_full = str((item.raw_refs or {}).get("repo") or "")
        owner, _, repo_name = repo_full.partition("/")
        issue_number = int((item.raw_refs or {}).get("number") or 0)
        handler = "github_issue_draft_pr"
        needs_approval = True
        payload = {
            "owner": owner,
            "repo": repo_name,
            "issue_number": issue_number,
            "issue_title": item.title,
            "issue_body": (item.body or "")[:4000],
            "base": "main",
            "body_preview": (item.body or "")[:500],
            "acceptance_criteria": list(item.acceptance or []),
            # Token never stored — TaskService injects at execute from connection
        }

    # Integrations owns github_issue_draft_pr — register before TaskService.create
    # validates HANDLERS (API lifespan / worker startup also register; tests may not).
    if handler != "echo":
        from ai_hub_integrations.task_handlers import ensure_handlers_registered

        ensure_handlers_registered()

    svc = TaskService(session, hub_id, user_id)
    task = await svc.create(
        title=f"[{item.provider}] {item.title}"[:300],
        needs_confirmation=needs_approval,
        handler=handler,
        payload=payload,
        idempotency_key=key,
    )
    # Enrich checkpoint with integration lifecycle fields
    cp = dict(task.checkpoint or {})
    cp.update(
        {
            "idempotency_key": key,
            "source": {
                "provider": item.provider,
                "external_id": item.external_id,
                "kind": item.kind,
                "url": item.url,
                "connection_id": str(connection_id) if connection_id else None,
            },
            "scope": {"project_hint": item.project_hint, "owner": item.owner},
            "acceptance_criteria": list(item.acceptance or []),
            "risk": item.risk,
            "execution_plan": list(DEFAULT_PLAN),
            "plan_step": "triage",
            "run_ids": [],
            "artifacts": [],
            "pr_links": [item.url] if item.kind == "pr" and item.url else [],
            "approvals": [],
            "retries": 0,
            "raw_refs": dict(item.raw_refs or {}),
        }
    )
    task.checkpoint = cp
    if needs_approval:
        task.status = TaskStatus.WAITING_APPROVAL.value
    await session.flush()
    return {
        "task_id": str(task.id),
        "deduped": False,
        "status": task.status,
        "idempotency_key": key,
        "plan_step": cp["plan_step"],
    }
