# PROGRESS — Prompt 07 (Coding agent: Issue → Draft PR с тестами)

| Поле | Значение |
|------|----------|
| Дата (UTC) | 2026-12-18 |
| Статус | **DONE_WITH_LIMITATIONS** |
| Live GitHub / LLM codegen | **NOT RUN** |
| Push | не выполнялся |
| HEAD | `e2229db` (dirty 00–07) |

## Сделано

Sandbox fixture + обязательный pytest gate до Draft PR; allowlist; scrub injection; clarify AC; токен только в publisher; без auto-merge.

## Тесты

`test_coding_agent_workflow` + `test_github_issue_draft_pr`: **16 passed**. Live GH: **NOT RUN**.

## Ограничения

Нет LLM codegen и live clone; мягкая изоляция (temp dir). G-05 echo для non-GitHub — открыт.

## Далее

Prompt **08**.
