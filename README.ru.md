# AI Hub Factory

[English](README.md) | **Русский**

Self-hosted AI Hub для команды ~5 человек. Shared или Dedicated экземпляры, узкие агенты, режимы сессии как в Cursor, cost-first роутинг моделей и privacy-first мост в VS Code.

## Зачем

Уйти от потолка $20×5 Cursor к контролируемым API-затратам: жёсткие бюджеты, дешёвые модели по умолчанию, сильные — только на сложные задачи.

## Возможности

- Хабы **Dedicated / Shared** из одного кода
- **40+ узких агентов**, авто-роутер и Multitask-пайплайны
- **Режимы:** Plan / Ask / Agent / Debug / Multitask
- **Working Profile** — устойчивый стиль работы между сессиями
- Единая история **Web + Telegram + VS Code**
- **MCP Manager**, каталог skills, менеджеры проектов и задач
- **Operator Mode** (только owner) для авторизованного security-testing
- **Мастер секретов** — ключи без «разбираться заранее»
- Дашборд usage + экспорт **CSV/JSON**

## Стек

FastAPI · Next.js · aiogram · LiteLLM · PostgreSQL/pgvector · Redis/ARQ · Docker Compose

## Быстрый старт

```bash
# Нужны: Docker, Docker Compose, Git
cp -r instances/_template instances/dev
cp instances/dev/secrets.env.example instances/dev/secrets.env
# Отредактируйте instances/dev/hub.yaml и secrets.env

./deploy/scripts/install.sh --instance dev
curl http://localhost:8000/health
```

Web UI: http://localhost:3000 (когда поднят web-сервис).

Документация: [docs/deploy.md](docs/deploy.md), [docs/cost.md](docs/cost.md).

## Структура репозитория

```
apps/          # api, web, worker, bot, vscode-extension, local-bridge
packages/      # core, llm, memory, agents, mcp_manager, …
deploy/        # Docker, install/update, Ansible
instances/     # конфиг экземпляров (в git только _template)
docs/          # архитектура, деплой, агенты, privacy, cost
tests/
```

## Лицензия

[MIT](LICENSE)

## Участие

См. [CONTRIBUTING.md](CONTRIBUTING.md) / [CONTRIBUTING.ru.md](CONTRIBUTING.ru.md).
