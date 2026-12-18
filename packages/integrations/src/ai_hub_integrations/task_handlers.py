"""Task handlers owned by Integrations — registered into ai_hub_tasks at process start.

Keeps ``ai_hub_tasks`` free of imports from ``ai_hub_integrations`` (architecture edge).
"""

from __future__ import annotations

from typing import Any

from ai_hub_tasks.handlers import register_handler

_REGISTERED = False


async def handle_github_issue_draft_pr(payload: dict[str, Any]) -> dict[str, Any]:
    """Issue → sandbox checkout → tests → draft PR only if tests pass (no merge)."""
    from ai_hub_integrations.github_workflow import run_issue_to_draft_pr

    owner = str(payload.get("owner") or "").strip()
    repo = str(payload.get("repo") or "").strip()
    issue_number = int(payload.get("issue_number") or 0)
    if not owner or not repo or not issue_number:
        return {"ok": False, "error": "owner_repo_issue_required", "retryable": False}

    mock_flag = payload.get("mock")
    mock: bool | None
    if mock_flag is None:
        mock = None
    else:
        mock = bool(mock_flag)

    acceptance = payload.get("acceptance") or payload.get("acceptance_criteria")
    if isinstance(acceptance, str):
        acceptance = [acceptance]
    if not isinstance(acceptance, list):
        acceptance = None

    result = await run_issue_to_draft_pr(
        owner=owner,
        repo=repo,
        issue_number=issue_number,
        issue_title=str(payload.get("issue_title") or payload.get("title") or f"Issue {issue_number}"),
        issue_body=str(payload.get("issue_body") or ""),
        base_branch=str(payload.get("base") or "main"),
        access_token=str(payload.get("access_token") or "") or None,
        mock=mock,
        task_id=str(payload.get("task_id") or "") or None,
        acceptance=acceptance,
        apply_fix=bool(payload.get("apply_fix", True)),
    )
    if not result.ok:
        err = result.error or "github_workflow_failed"
        needs_clarification = bool((result.data or {}).get("needs_clarification")) or err in {
            "missing_acceptance_criteria",
            "unsafe_request",
            "clarification_required",
        }
        return {
            "ok": False,
            "error": err,
            "retryable": err.startswith("http_") or err.startswith("http_error:"),
            "needs_approval": needs_clarification or err == "high_risk_paths_need_approval",
            "needs_clarification": needs_clarification,
            "data": result.data,
            "mock": result.mock,
            "tests_run": bool((result.data or {}).get("tests_run")),
            "tests_passed": bool((result.data or {}).get("tests_passed")),
            "merged": False,
            "draft": False,
        }
    data = dict(result.data)
    if not data.get("tests_run") or not data.get("tests_passed"):
        return {
            "ok": False,
            "error": "tests_required_before_pr",
            "retryable": False,
            "data": data,
            "merged": False,
        }
    data.setdefault("merged", False)
    data.setdefault("draft", True)
    data.setdefault("auto_merge", False)
    return {
        "ok": True,
        "mock": result.mock,
        "pr_or_artifact": data,
        **{k: v for k, v in data.items() if k not in {"audit"}},
        "audit": data.get("audit"),
    }


def ensure_handlers_registered() -> None:
    global _REGISTERED
    if _REGISTERED:
        return
    register_handler("github_issue_draft_pr", handle_github_issue_draft_pr)
    _REGISTERED = True
