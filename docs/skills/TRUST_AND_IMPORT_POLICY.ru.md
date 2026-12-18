# Доверие к skill и политика импорта

## Правила

1. **Импортированные skills по умолчанию в карантине / не доверены.**
2. Статическая валидация перед загрузкой в каталог (injection, credentials, встроенные скрипты).
3. **Никакого автоматического исполняемого кода** из пакетов skill.
4. **Без эскалации прав** — импортированные permissions сводятся к `prompt` (+ опциональный read-only allowlist).
5. Для ревью импорта обязательны метаданные происхождения (`source_uri` / publisher) и **license**.
6. Skills **никогда не получают credentials** и **не могут менять политику безопасности**; они только описывают workflow / ожидаемый результат в рамках уже выданных возможностей.
7. Текст skill в карантине не применяется как system instructions до продвижения статуса после человеческого ревью.

## API

- `ai_hub_skills.trust.validate_import(...)`
- `ai_hub_skills.trust.quarantine_imported_manifest(...)`
- `ai_hub_skills.trust.skills_cannot_receive_credentials()`