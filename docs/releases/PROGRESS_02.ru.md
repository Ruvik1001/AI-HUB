# PROGRESS — Prompt 02 (TENANCY / RLS / AUTHZ)

| Поле | Значение |
|-------|--------|
| Дата (UTC) | 2026-12-18 |
| Status | **DONE_WITH_LIMITATIONS** |
| Baseline | `e2229db` |
| Push | **не** выполнен (Rule 10) |

## Итог

Fail-closed isolation для **dedicated** + `aihub_app`. Shared multi-tenant — unsupported. SF-01/G-01 закрыты для supported path.

## Тесты

Unit/static: **8 passed**. Live Postgres на этом хосте: **NOT RUN** (ожидается CI).

## Rollout

`upgrade 0009` → `ensure_app_db_role` → `DATABASE_URL=aihub_app` → `HUB_MODE=dedicated` → `diagnose_db_tenancy.py`.

Полный список файлов — в `PROGRESS_02.md`.
