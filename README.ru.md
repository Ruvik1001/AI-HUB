# AI Hub Factory

[English](README.md) | **Русский**

Self-hosted **AI Hub** для небольшой команды (~5 человек): общий контур для чата, кода, ops и документов — с жёстким контролем стоимости, privacy-first инструментами и Cursor-подобным workflow в Web, Telegram и VS Code.

## Цели

| Цель | Смысл |
|------|--------|
| **Cost-first** | Дешёвые модели по умолчанию; сильные — только когда нужно; дневные/месячные бюджеты с hard-stop |
| **Единый continuum** | Одна история чата между Web, Telegram и VS Code — не пять изолированных подписок Cursor |
| **Контроль оператора** | SSH/infra для owner/admin; free-form shell по умолчанию выключен |
| **Privacy** | Локальный VS Code bridge для репозитория; секреты только в instance-конфиге |
| **Честный продукт** | Health/capabilities отражают реальные возможности (tasks, MCP, indexer) |

Типичная мотивация: заменить ~5× Cursor Pro на контролируемый pay-per-token и свой хаб.

## Что внутри

- Хабы **Dedicated / Shared** из одного кода (`instances/<hub>/`)
- **Режимы:** Ask / Plan / Agent / Debug / Multitask
- **Узкие агенты** + каталог skills
- **Каналы:** Web, Telegram-бот, расширение VS Code (PC bridge)
- **Инструменты:** web/http, документы/pptx, Hub files, local_* через VS Code, structured SSH, `telegram_send`
- **Operator Mode** для авторизованных infra-операций
- Дашборд **usage** + экспорт CSV/JSON
- Прод-стек на **Docker Compose** (API, bot, web, Postgres/pgvector, Redis)

## Стек

FastAPI · Next.js · aiogram · LiteLLM-совместимый роутинг · PostgreSQL/pgvector · Redis/ARQ · Docker Compose · VS Code extension

## Структура репозитория

```
apps/          # api, web, worker, bot, vscode-extension, local-bridge
packages/      # core, llm, memory, agents, channels, mcp_manager, …
deploy/        # Docker, install/update, Ansible
instances/     # конфиг хабов (в git только _template)
docs/          # архитектура, деплой, продукт, security, процесс, …
tests/
```

## Быстрый старт (локально)

```bash
# Нужны: Docker, Docker Compose, Git; для API-only: Python 3.12 + uv, Node 20+
cp -r instances/_template instances/dev
cp instances/dev/secrets.env.example instances/dev/secrets.env
# Отредактируйте instances/dev/hub.yaml и secrets.env

./deploy/scripts/install.sh --instance dev
curl http://localhost:8000/health
```

- API: `http://localhost:8000` (в prod compose часто порт `8100`)
- Web: `http://localhost:3000` при профиле `web`

Без полного Compose: [docs/local-run.md](docs/local-run.md).

## Как устроен прод-деплой

1. **Один хаб = один каталог** `instances/<id>/` (`hub.yaml` + `secrets.env`) и один Compose-проект.
2. **Доставка кода:** контекст сборки — репозиторий (или tarball). Образы: `Dockerfile.api` / `.bot` / `.web` / `.worker`.
3. **Compose:** `deploy/docker/docker-compose.prod.yml` — Postgres, Redis, API, bot; **web** через profile `web`.
4. **Секреты:** никогда в git. Только на хосте в `instances/<id>/secrets.env` (плюс SSH-ключ / `known_hosts` при необходимости).
5. **Скрипты:** `install.sh`, `update.sh`, `healthcheck.sh`; опционально Ansible.
6. **Health:** `GET /health` (DB/Redis + флаги честности worker/MCP/indexer).

Подробнее: [docs/deploy.md](docs/deploy.md), [docs/operations/PRODUCTION_RUNBOOK.md](docs/operations/PRODUCTION_RUNBOOK.md), [docs/how-to-use.ru.md](docs/how-to-use.ru.md).

### Расширение VS Code

```bash
cd apps/vscode-extension
npm install && npm run package
# Установите .vsix, задайте aihub.apiUrl, затем «AI Hub: Login»
```

## Индекс документации

Полный перечень Markdown-документов репозитория — в английской версии [README.md](README.md#documentation-index) (таблицы по разделам: Start here, Architecture, ADR, Product, Security, Operations, Quality, Commercialization, Audit/Process).

Кратко по-русски — с чего начать:

| Документ | О чём |
|----------|--------|
| [docs/how-to-use.ru.md](docs/how-to-use.ru.md) | Подключение Web / Telegram / VS Code |
| [docs/local-run.md](docs/local-run.md) | Локальный запуск |
| [docs/deploy.md](docs/deploy.md) | Установка инстанса, update, Ansible |
| [docs/architecture.md](docs/architecture.md) | Архитектура |
| [docs/cost.md](docs/cost.md) | Бюджеты |
| [docs/privacy.md](docs/privacy.md) | Privacy |
| [docs/agents.md](docs/agents.md) | Агенты |
| [docs/roadmap.md](docs/roadmap.md) | Роадмап |
| [docs/product/FEATURE_MATRIX.md](docs/product/FEATURE_MATRIX.md) | Матрица возможностей |
| [docs/security/THREAT_MODEL.md](docs/security/THREAT_MODEL.md) | Threat model |
| [docs/operations/PRODUCTION_RUNBOOK.md](docs/operations/PRODUCTION_RUNBOOK.md) | Runbook |
| [CONTRIBUTING.ru.md](CONTRIBUTING.ru.md) | Участие в разработке |

Остальные файлы в `docs/**` перечислены в [README.md](README.md#documentation-index).

## Участие

См. [CONTRIBUTING.ru.md](CONTRIBUTING.ru.md). Обсуждения и PR приветствуются; не коммитьте секреты, реальные instance-данные и черновики AI-планов/промптов.

## Лицензия

[MIT](LICENSE)
