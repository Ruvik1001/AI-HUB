# AI Hub Factory

[English](README.md) | **Русский**

Self-hosted **AI Hub**: общий контур чата, кода, ops и документов — с контролем стоимости, privacy-first и Cursor-подобным workflow в Web, Telegram и VS Code.

**Стартовый сценарий:** небольшая команда (~5 активных операторов) на single-node Compose. Это **рекомендуемая точка входа**, а не жёсткий лимит числа учёток. Масштаб: [docs/engineering/CAPACITY_AND_SCALING.ru.md](docs/engineering/CAPACITY_AND_SCALING.ru.md). Не заявлять «1000 users proven» без load evidence.

## Для кого

- Self-hosted команды от starter Hub до крупной single-org (архитектура целится на 1000+ *учёток*; concurrent AI — отдельная метрика)  
- Операторы, готовые к честному **pilot** (beta, без invented SLA/сертификатов)  
- Контрибьюторы с Docker / Python / опционально Node  

Это **не** продукт Microsoft и **не** managed SaaS с коммерческой поддержкой ([docs/community/SUPPORT.ru.md](docs/community/SUPPORT.ru.md)).

## Цели

| Цель | Смысл |
|------|--------|
| **Cost-first** | Дешёвые модели по умолчанию; жёсткие бюджеты |
| **Единый continuum** | Одна история Web + Telegram + VS Code |
| **Контроль оператора** | SSH/infra для уполномоченных; free-form shell выключен |
| **Privacy** | Локальный VS Code bridge; секреты только в instance-конфиге |
| **Честный продукт** | Health отражает реальные возможности |

## Что внутри

- Хабы Dedicated / Shared (`instances/<hub>/`)
- Режимы Ask / Plan / Agent / Debug / Multitask
- Агенты + skills; Web + Telegram + VS Code
- Инструменты: web/docs, local_*, structured SSH, `telegram_send`
- Operator Mode, usage, Docker Compose

## Стек

FastAPI · Next.js · aiogram · OpenAI-compatible ModelRouter (опциональный LiteLLM gateway) · PostgreSQL · Redis/ARQ · Docker Compose · VS Code extension

Честная матрица: [docs/features.ru.md](docs/features.ru.md). MCP/artifacts/ops — **beta**; pgvector в текущих миграциях нет.

Архитектура (диаграмма): ![architecture](docs/assets/architecture.png). Live UI screenshots текущего билда — **NOT RUN** ([docs/assets/README.ru.md](docs/assets/README.ru.md)).

## Быстрый старт

Секреты — только из `secrets.env.example`, без undocumented ключей от maintainers.

```bash
uv sync
./scripts/dev_check.sh   # или scripts/dev_check.ps1

cp -r instances/_template instances/dev
cp instances/dev/secrets.env.example instances/dev/secrets.env
# hub.yaml + secrets.env

./deploy/scripts/install.sh --instance dev
curl -s http://localhost:8000/livez
curl -s http://localhost:8000/readyz
curl -s http://localhost:8000/health
```

Dev Container: [`.devcontainer/`](.devcontainer/).  
Демо: [docs/demo/README.md](docs/demo/README.md).  
Подробнее: [docs/local-run.ru.md](docs/local-run.ru.md), [docs/deploy.ru.md](docs/deploy.ru.md), [docs/ux/OPERATOR_FIRST_RUN.ru.md](docs/ux/OPERATOR_FIRST_RUN.ru.md).

## Документация

Полная таблица EN/RU — в [README.md](README.md#documentation). У каждого `docs/**/*.md` есть соседний `*.ru.md` (`python scripts/check_docs_ru.py`). Кратко:

- [Матрица фич](docs/features.ru.md) · [API](docs/api.ru.md) · [Демо](docs/demo/README.ru.md)
- [Архитектура](docs/architecture.ru.md) · [Деплой](docs/deploy.ru.md) · [Локальный запуск](docs/local-run.ru.md)
- [Как пользоваться](docs/how-to-use.ru.md) · [Стоимость](docs/cost.ru.md) · [Privacy](docs/privacy.ru.md)
- [Агенты и skills](docs/agents.ru.md) · [Artifact Factory](docs/artifacts.ru.md) · [Integrations](docs/integrations.ru.md) · [Ops / инциденты](docs/ops.ru.md) · [VS Code extension](docs/vscode-extension.ru.md)
- [SECURITY.ru.md](SECURITY.ru.md) · [CHANGELOG](CHANGELOG.md) · [Launch](docs/launch/habr-architecture.ru.md)
- [Как проходит запрос](docs/request-flow.ru.md)
- [Роадмап](docs/roadmap.ru.md) · [Безопасность](docs/security.ru.md) · [Эксплуатация](docs/operations.ru.md)
- [RC / hardening](docs/releases/RELEASE_CANDIDATE_REPORT.ru.md) · [Engineering](docs/engineering/CURRENT_STATE.ru.md)
- [Community](docs/community/OSS_READINESS.ru.md) · [MAINTAINERS.ru.md](MAINTAINERS.ru.md)
- [Участие](CONTRIBUTING.ru.md) · [Кодекс](CODE_OF_CONDUCT.ru.md)

## Ограничения

Pilot (`0.2.0-pilot`) — **NO-GO for GA** без [FINAL_ACCEPTANCE](docs/engineering/FINAL_ACCEPTANCE.md). Нет коммерческого SLA; Cosign **UNVERIFIED**. MCP/artifacts — **beta**.

## Участие

См. [CONTRIBUTING.ru.md](CONTRIBUTING.ru.md). `good first issue` — только после проверки maintainer ([TRIAGE.ru.md](docs/community/TRIAGE.ru.md)).

## Лицензия

[MIT](LICENSE). Notices: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
