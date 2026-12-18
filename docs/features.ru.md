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
- **MCP в chat** — **beta** (SDK v2 + grants); это **не** MCP GA
- **Artifact Factory** — beta; визуальный QA через LibreOffice опционален
- **Integrations / Ops** — beta; ops L1 runbooks симулированы
- **Мульти-тенант SaaS** — нет; изоляция = Compose-хаб + `hub_id` + частичный RLS
- **Сертификации / выдуманные % экономии / uptime** — не заявляем

Известные риски: [engineering/TECHNICAL_DEBT.md](engineering/TECHNICAL_DEBT.md).
