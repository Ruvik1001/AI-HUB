# Workflow релиза для сопровождающих

## Предусловия

1. CI `main` зелёный (jobs python + web + extension + compose)
2. Матрица фич ([docs/features.ru.md](../features.ru.md)) соответствует `product/capabilities` и известному долгу
3. Нет секретов в дереве (`gitleaks` в CI)
4. Alembic head применён на staging Postgres; бэкап через `deploy/scripts/backup.sh`
5. Раздел CHANGELOG `[Unreleased]` просмотрен и перенесён под заголовок версии

## Версионирование

- API/product pilot: `0.2.0-pilot` (capabilities API) до реального решения о GA  
- VS Code extension: `version` в `apps/vscode-extension/package.json` (сейчас `0.5.1`)  
- Git tags: `v0.2.0-pilot`, `vscode-v0.5.1` при нарезке артефактов  

**Подписание:** пока не стандарт. Не заявляйте подписанные релизы, пока cosign/sigstore (или эквивалент) не подключён и не проверен.

## Нарезать релиз

```bash
# 1. Обновить команды quality baseline (записать результаты в QUALITY_BASELINE.ru.md)
uv run ruff check .
uv run pytest -q
cd apps/web && npm ci && npm run lint && npm run build
cd ../vscode-extension && npm ci && npm run typecheck && npm test

# 2. Обновить CHANGELOG.md — Unreleased → версия + дата
# 3. Тег
git tag -a v0.2.0-pilot -m "pilot release"
# 4. Push тега когда готово (только maintainer)
```

## Деплой / откат

- Обновление: `deploy/scripts/update.sh --instance <id>` после pull image/tag  
- DB: апгрейды Alembic сначала forward-compatible; деструктивные изменения требуют явной заметки в миграции  
- Откат: redeploy предыдущего image tag; восстановление DB только с `CONFIRM=YES ./deploy/scripts/restore.sh backups/….sql.gz`  
- Health gate: `GET /livez`, `GET /readyz`, `GET /health` должны показывать DB ok  

## Контакты сопровождающих

Пока не опубликован публичный security mailbox, используйте **GitHub Security Advisories** в репозитории и/или аккаунт владельца репозитория. Задокументируйте выделенный email здесь, когда появится:

- Сообщения о безопасности: см. [SECURITY.md](../../SECURITY.md)  
- Триаж: GitHub Issues (bugs/features) + Discussions (design)

## Не делать

- Поставлять с `LLM_MOCK=1` в продакшене  
- Заявлять MCP GA, multi-tenant SaaS или compliance badges  
- Скрывать открытые TD-001 / TD-002 / footguns пути бэкапа в launch-постах  