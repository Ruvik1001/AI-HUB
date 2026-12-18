# Безопасность

Self-hosted хаб для небольшой команды. Сообщения об уязвимостях — только через корневой [SECURITY.md](../SECURITY.md).

## Кратко

- Изоляция: Compose-на-хаб + фильтры `hub_id` + **частичный** Postgres RLS (риск worker GUC — TD-001)
- Tools: policy default-deny; SSH structured; MCP только с grant
- Ops: только versioned allowlisted runbooks; kill switch
- Нет заявлений о SOC2/ISO/сертификациях

Полная threat-модель и residual risks: [security.md](security.md). Долг: [engineering/TECHNICAL_DEBT.md](engineering/TECHNICAL_DEBT.md).
