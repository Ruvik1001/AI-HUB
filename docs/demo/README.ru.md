# Публичное доказательство — воспроизводимые демо

Эти сценарии **привязаны к тестам и мокам репозитория**. Они не выдумывают скриншоты, экономию затрат или uptime.

Запуск (из корня репозитория):

```bash
# Windows PowerShell или Unix
uv sync --all-packages
uv run python scripts/demo_scenarios.py --list
uv run python scripts/demo_scenarios.py --all
# или один:
uv run python scripts/demo_scenarios.py --scenario mcp_chat
```

Окружение для всех демо:

```text
LLM_MOCK=1
AIHUB_SKIP_ARQ=1
AIHUB_ALLOW_INLINE_TASKS=1
AIHUB_APPROVALS_MEMORY=1
AIHUB_INTEGRATIONS_MOCK=1
```

| # | Сценарий | Команда / evidence | Допустимое заявление о статусе |
|---|----------|--------------------|-------------------------------|
| 1 | MCP server → tool из чата | `pytest tests/test_mcp_chat_loop.py -q` | MCP **beta** |
| 2 | Issue в кодовой базе → plan → изолированный fix → tests → PR | `pytest tests/test_integrations_framework.py -q` + в доке: полный coding sandbox e2e **experimental** | Integrations **beta**; sandbox **experimental** |
| 3 | PPTX/DOCX + render QA | `pytest tests/test_artifact_factory.py -q` (маркер LibreOffice опционален, не обязателен) | Artifacts **beta**; visual QA опционален |
| 4 | Сводка встречи → tasks | `pytest tests/test_integrations_framework.py -q` (путь consent для meeting) | Meeting connector **beta** |
| 5 | Инцидент 5xx → evidence → safe runbook | `pytest tests/test_ops_incidents.py -q` | Ops **beta**; L1 симулирован |

## Политика скриншотов

- Предпочитайте снимок **вашей** локальной сессии Web/VS Code после зелёного прогона демо  
- Не коммитьте сфабрикованные графики «до/после cost»  
- Опциональные реальные скриншоты кладите в `docs/demo/screenshots/` с однострочным caption-файлом (`*.txt`): host + date + command  

## Честность при сбоях

Если сценарий упал, в launch-посте нужно сказать, что он упал — не молча пропускать.  
`scripts/demo_scenarios.py` завершается с ненулевым кодом, если любой выбранный сценарий падает; он не скрывает pytest skips, если сам модуль теста их не помечает.