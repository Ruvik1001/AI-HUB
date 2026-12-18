# Фреймворк интеграций

Коннекторы в `packages/integrations`. Не заменяют MCP и не переписывают chat. Не один generic HTTP handler.

## Готовность категорий (честно)

| Категория | Первый коннектор | Readiness | Mock E2E | Live E2E |
|-----------|------------------|-----------|----------|----------|
| Repository | GitHub | beta | pass | **NOT RUN** |
| Tracker | Linear (Jira не shipped) | experimental | pass | **NOT RUN** |
| Calendar | Google (MS Graph не shipped) | experimental | pass | **NOT RUN** |
| Meeting | meeting ingest | experimental | pass | **NOT RUN** |
| Notify | telegram_notify | beta/experimental | pass | **NOT RUN** |

GitLab / Jira / Slack / email / MS Graph / Zoom live — **not shipped**.

## Правила

- Токены только Fernet `secret_blob`; не в логах/LLM
- `connected` только после HEALTH
- PKCE S256 на authorize
- Consent на транскрипты отдельно от calendar OAuth

UI: `/integrations`. Подробности EN: [integrations.md](integrations.md).
