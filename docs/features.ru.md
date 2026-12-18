# Матрица возможностей (честная)

Статусы согласованы с `GET /api/v1/product/capabilities` и engineering-инвентарём.  
Маркетинговые формулировки **не сильнее** этой таблицы. Полная EN-версия: [features.md](features.md).

| Статус | Смысл |
|--------|--------|
| `ready` | Работает при корректной конфигурации |
| `beta` | Можно пользоваться; есть пробелы / моки |
| `experimental` | Только по флагу / в lab |
| `config_required` | Код есть; нужны секреты/провайдеры |
| `disabled` | Выключено по умолчанию |

## Кратко

- **Chat sync** — ready при провайдере; streaming **не GA**
- **MCP в chat** — **beta** (SDK 2.3.0, session pool, STDIO+Streamable HTTP, grant recheck); это **не** MCP GA (live container E2E NOT RUN)
- **Artifact Factory** — beta; structural QA всегда; `visual_qa_ready` только с LibreOffice, иначе `visual_check_not_performed`
- **Integrations / Ops** — beta; ops L1 runbooks симулированы
- **Observability / SLO** — beta; метрики/probes/SLO/дашборды; load/chaos harness есть; prod scrape и chaos **NOT RUN** (без 99.9%)
- **Web UX** — beta; Setup wizard, context bar, честные badges; Playwright E2E **NOT RUN**; OAuth Connect в UI ограничен
- **Мульти-тенант SaaS** — нет; изоляция = Compose-хаб + `hub_id` + частичный RLS
- **Сертификации / выдуманные % экономии / uptime** — не заявляем

Известные риски: [engineering/TECHNICAL_DEBT.md](engineering/TECHNICAL_DEBT.md).
