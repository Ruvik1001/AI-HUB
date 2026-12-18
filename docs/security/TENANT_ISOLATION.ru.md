# Изоляция tenant / hub

## Модель

- Каждая строка tenant-owned tables несёт `hub_id`.
- PostgreSQL **FORCE ROW LEVEL SECURITY** с политикой `hub_isolation`.
- Политика **fail-closed** (миграция `0008`): отсутствующий/пустой `app.hub_id` не совпадает **ни с одной** строкой.
- GUC `app.hub_id` задаётся transaction-locally через `set_config(..., is_local=true)` из доверенного JWT/`HUB_ID` на сервере — никогда только из client-supplied body fields.

## App DB role

| Role | Назначение |
|------|---------|
| `aihub` | Bootstrap / migrate (superuser в default images — **обходит RLS**) |
| `aihub_app` | API + worker runtime (`NOSUPERUSER`, `NOBYPASSRLS`) |

Compose `DATABASE_URL` должен использовать **`aihub_app`**. Migrate использует `DATABASE_URL_ADMIN` / `aihub`.

## Workers

`run_task` и `recover_stale_tasks` вызывают `set_hub_rls` до запросов. Reconciliation итерирует `AIHUB_RECONCILE_HUBS` или `HUB_ID` (без cross-hub superuser sweep).

## Single-tenant self-hosted

Используйте `HUB_MODE=dedicated` и один `HUB_ID`. RLS всё равно применяется (defense in depth). Dedicated DB на hub остаётся рекомендуемой для multi-hub fleets.

## Tests

- Static: `tests/test_rls_fail_closed_policy.py`
- Live Postgres: `tests/test_rls_postgres.py` (`pytest -m postgres`)