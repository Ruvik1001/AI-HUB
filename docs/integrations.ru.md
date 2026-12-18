# Integration framework

Коннекторы SaaS — пакет `packages/integrations`. Это не замена MCP и не перепись chat orchestration.

## Правила

- Токены только в Fernet `secret_blob` (не в JSON configs / audit / LLM).
- Запись наружу — через approval.
- OAuth календаря ≠ согласие на транскрипт встречи.
- Webhook идемпотентен по `delivery_fingerprint`; задачи — по `provider+external_id`.

## Провайдеры v1

| Provider | Назначение |
|----------|------------|
| github | E2E: OAuth → repos/issues/PR/checks → webhook → Task |
| linear | Task tracker |
| google_calendar | События + prep; инвайты с confirmation |
| meeting | Транскрипт только с `transcript_consent` |

Мок: `AIHUB_INTEGRATIONS_MOCK=1`. Подробности EN: [integrations.md](integrations.md).
