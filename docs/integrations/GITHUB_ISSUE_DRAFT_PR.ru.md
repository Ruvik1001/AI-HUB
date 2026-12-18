# GitHub Issue → Draft PR

## Что есть

1. Issue webhook → Hub Task с handler `github_issue_draft_pr` (не `echo`).
2. Task стартует в **WAITING_APPROVAL** — Draft PR не создаётся без approval.
3. При execute: pin base SHA → ветка `aihub/issue-{n}-{sha8}` → commit `.aihub/issue-{n}.md` → открытие **draft** PR (`draft: true`).
4. **Никогда не auto-merge.** В результате всегда `merged: false`.
5. Token читается из encrypted connection при execute — **не** хранится в checkpoint задачи.
6. Mock (`AIHUB_INTEGRATIONS_MOCK=1` / `mock:true` / токен `gho_mock*`) явно помечает `mock: true` и не выдаёт mock URL за живой PR.

## Чего ещё нет

- Isolated sandbox / CI tests перед PR (`tests_run` сейчас всегда `false`).
- Force-push / перезапись существующей ветки (есть ветка → fail `branch_exists`).
- Полноценный coding-agent diff сверх triage note.

## Доказательства

- `packages/integrations/src/ai_hub_integrations/github_workflow.py`
- `packages/tasks/src/ai_hub_tasks/handlers.py` (`github_issue_draft_pr`)
- `tests/test_github_issue_draft_pr.py`
