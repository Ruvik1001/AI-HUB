# GitHub Issue → Draft PR

## What ships

1. Issue webhook → Hub Task with handler `github_issue_draft_pr` (not `echo`).
2. Task starts in **WAITING_APPROVAL** — no Draft PR until a human approves.
3. On execute: pin base SHA → create branch `aihub/issue-{n}-{sha8}` → commit `.aihub/issue-{n}.md` triage note → open **draft** PR (`draft: true`).
4. **Never auto-merges.** Result always reports `merged: false`.
5. Token is read from the encrypted integration connection at execute time — **not** stored in the task checkpoint.
6. Mock mode (`AIHUB_INTEGRATIONS_MOCK=1` or `mock:true` / `gho_mock*` token) returns an explicit `mock: true` payload and never invents a live PR URL as real.

## What does not ship yet

- Isolated sandbox / CI test execution before opening the PR (`tests_run` is always `false` today).
- Force-push or overwrite of an existing branch (existing branch → hard fail `branch_exists`).
- Full coding-agent code changes beyond the triage note file.

## Evidence

- `packages/integrations/src/ai_hub_integrations/github_workflow.py`
- `packages/tasks/src/ai_hub_tasks/handlers.py` (`github_issue_draft_pr`)
- `tests/test_github_issue_draft_pr.py`
