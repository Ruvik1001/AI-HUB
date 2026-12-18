"""GitHub Issue → tested Draft PR (coding agent entrypoint).

Delegates to ``coding_agent``: sandbox + tests are mandatory before any PR.
Never auto-merges or deploys. Mock publish is allowed only after real local tests pass.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from ai_hub_integrations.coding_agent.orchestrator import run_coding_agent_workflow


@dataclass
class WorkflowResult:
    ok: bool
    data: dict[str, Any] = field(default_factory=dict)
    error: str | None = None
    mock: bool = False


async def run_issue_to_draft_pr(
    *,
    owner: str,
    repo: str,
    issue_number: int,
    issue_title: str,
    issue_body: str = "",
    base_branch: str = "main",
    access_token: str | None = None,
    mock: bool | None = None,
    task_id: str | None = None,
    acceptance: list[str] | None = None,
    apply_fix: bool = True,
) -> WorkflowResult:
    """Create Draft PR only after isolated tests pass. Failures return ``ok=False``."""
    result = await run_coding_agent_workflow(
        owner=owner,
        repo=repo,
        issue_number=issue_number,
        issue_title=issue_title,
        issue_body=issue_body,
        base_branch=base_branch,
        access_token=access_token,
        mock=mock,
        task_id=task_id,
        acceptance=acceptance,
        apply_fix=apply_fix,
    )
    return WorkflowResult(ok=result.ok, data=result.data, error=result.error, mock=result.mock)
