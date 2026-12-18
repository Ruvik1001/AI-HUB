# PROGRESS — Prompt 00 (GLOBAL RULES)

| Поле | Значение |
|-------|--------|
| Дата (UTC) | 2026-12-18 |
| Prompt | `tmp/prompts/00_GLOBAL_RULES.md` |
| Status | **DONE** (правила приняты; код продукта в этом prompt не менялся) |
| Platform branch | `main` |
| Platform HEAD | `e2229db2011962221af2b4d2008c9e59f0c368c7` (clean vs `origin/main`) |
| IDE branch | `main` |
| IDE HEAD | `b2494fcb705dc02a7a1ba33a8b2f1aa479f5d8d3` (clean vs `origin/main`) |

## Scope

Принять непереговорные правила commercial readiness для prompts `01`–`23`. Зафиксировать формат отчёта и артефакт PROGRESS.

## Files

| Path | Action |
|------|--------|
| `docs/releases/PROGRESS_00.md` | создан |
| `docs/releases/PROGRESS_00.ru.md` | создан |

Код runtime/приложения под Prompt 00 не менялся.

## Findings confirmed / dismissed (на HEAD)

| Finding | Статус на `e2229db` | Evidence |
|---------|---------------------|----------|
| GitHub issue intake через `echo` | **Исправлено для github issues** | `task_intake.py` → `github_issue_draft_pr` |
| RLS fail-open | **Миграция есть** | `0008`; live Postgres — CI-only / NOT RUN локально |
| Mock success draft-PR | **Только явный mock** | `mock:true` / fail без токена |
| Push без указания | **Смена политики** | Rule 10: push только по явной просьбе |

## Tests

| Команда | Результат |
|---------|--------|
| Product tests Prompt 00 | **N/A** |
| Compose / Postgres live | **NOT RUN** |

## Limitations

- Полный baseline audit — Prompt 01.
- `echo` ещё зарегистрирован для не-GitHub / chat multitask — долг по rule 4.
- Docker Desktop локально мог быть недоступен → gates остаются `NOT RUN`.

## Migration / deployment

Нет для Prompt 00.

## Git SHA

- Platform: `e2229db`
- IDE: `b2494fc`
