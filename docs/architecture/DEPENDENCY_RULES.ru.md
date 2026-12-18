# Правила зависимостей и проверки

## Слои

1. **Доменные пакеты** (`packages/*`) — бизнес-логика; без импортов FastAPI/ARQ/aiogram/provider SDK.
2. **Ports** (`ai_hub_core.ports`) — протоколы authz, audit, cost, timeout.
3. **Adapters** (`ai_hub_core.adapters`) — SQL/role-реализации портов.
4. **Entrypoints** (`apps/*`) — собирают use case’ы; подключают адаптеры.

## Принудительное соблюдение

```bash
python scripts/check_architecture.py
python -m pytest tests/test_architecture_boundaries.py -q
```

Правила заданы в `ai_hub_core.architecture.deps.ALLOWED_EDGES`.

## Доступ к данным

Владельцы таблиц: `ai_hub_core.architecture.data_ownership.TABLE_OWNERS`.

Кросс-модульный доступ к БД **запрещён**; вызывайте фасад владельца (`TaskService`, `McpManager`, …).

## Публичные импорты

Предпочтительно:

```python
from ai_hub_tasks.api import TaskService
from ai_hub_core.api import AuthzPort, EventEnvelope
```

а не глубокие внутренние модули.