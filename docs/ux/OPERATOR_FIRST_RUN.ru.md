# Первичная настройка для оператора (без разработчика)

После создания админа на Home откройте мастер **Настройка** (`/setup`).

## Чеклист

1. Учётная запись админа
2. Инстанс / hub — `/health`
3. Провайдер — ключи в env хоста (UI format-check **не** сохраняет секреты)
4. Проверка модели — Chat при `ready` или lab `LLM_MOCK=1`
5. Бюджеты — `/usage`
6. Хранилище / очередь — Redis + worker
7. Интеграции — опционально; OAuth Connect в UI ограничен
8. Backup — скрипты deploy; restore drill может быть NOT RUN
9. Безопасность — роли, MCP grants, sandbox/operator

Статусы — из `GET /api/v1/product/capabilities`. Подробнее: [OPERATOR_FIRST_RUN.md](OPERATOR_FIRST_RUN.md).
