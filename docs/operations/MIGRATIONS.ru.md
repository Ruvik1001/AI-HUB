# Миграции базы данных

## Плоскость управления

- **Авторитетный инструмент:** Alembic в `packages/core/alembic`
- **Production:** one-shot контейнер `migrate` / `python -m ai_hub_core migrate`
- **API:** `AIHUB_AUTO_MIGRATE=0`, чтобы реплики не гоняли DDL параллельно
- **Локальная разработка:** `AIHUB_AUTO_MIGRATE=1` (по умолчанию) при старте API

```bash
# В образе migrate / venv
python -m ai_hub_core migrate --database-url "$DATABASE_URL"
python -m ai_hub_core current --database-url "$DATABASE_URL"
```

## Дисциплина expand / contract

1. **Expand:** добавить nullable-колонки / новые таблицы; выкатить код, который пишет и old+new, или только new с defaults.
2. **Мигрировать данные** (батчами) при необходимости.
3. **Contract:** удалять старые колонки/таблицы только в **следующем** релизе после обновления всех читателей.

Разрушительные изменения в том же релизе, что и жёсткий cutover читателей, требуют окна обслуживания и проверенного restore.

## Правило для нескольких реплик

Только **одна** migrate job на среду на релиз. Блокировать старт API/воркеров на `service_completed_successfully`.