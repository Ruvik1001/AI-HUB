# GitHub Issue → Draft PR с обязательными тестами

## Что есть

1. Webhook с проверкой подписи → Task `github_issue_draft_pr` + дедуп delivery.
2. **WAITING_APPROVAL** до публикации.
3. Coding agent: allowlist, scrub injection, clarify AC, sandbox + **pytest gate**, затем draft PR.
4. Токен GitHub только в trusted publisher; в sandbox/test process — нет.
5. Падение тестов → без PR. Auto-merge/deploy выключены.

## Частично

- Fixture sandbox: да. Live clone + LLM codegen: **нет**. Жёсткий Docker sandbox: **NOT RUN**.

## Доказательства

`coding_agent/`, `fixtures/coding_demo/`, `tests/test_coding_agent_workflow.py`.
