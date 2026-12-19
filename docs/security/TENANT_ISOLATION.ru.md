# Изоляция tenant / hub

Канон (полная спецификация): [`TENANT_ISOLATION.md`](TENANT_ISOLATION.md).

## Краткие правила

- **Hub** = tenancy key (`hub_id` + GUC `app.hub_id`). **Tenant** = синоним hub.
- Контекст authz только **server-derived** (`Settings.hub_id` + JWT match + роль из БД). Body `hub_id`/`tenant_id` не доверяем.
- Неаутентифицированные `register` / `login` / `refresh` используют `get_db_hub_scoped` (G-P0-01).
- RLS **fail-closed** (миграции `0008`/`0009`): пустой GUC → 0 строк; `FORCE ROW LEVEL SECURITY`.
- Runtime роль **`aihub_app`** (NOSUPERUSER, NOBYPASSRLS, без CREATE). Migrate — отдельно.
- **`HUB_MODE=dedicated`** — поддерживаемый путь. **`shared`** — unsupported без `AIHUB_ALLOW_SHARED_MULTI_TENANT=1` (только lab).
- Диагностика: `uv run python scripts/diagnose_db_tenancy.py` (без секретов в выводе).
- Доказательства RLS: `pytest -m postgres` на реальном PostgreSQL (CI), включая `tests/test_auth_rls_postgres.py`; SQLite не считается.
