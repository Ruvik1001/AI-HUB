# Habr draft — AI Hub Factory: self-hosted team AI without the fairy tale

> **Status:** draft for maintainers. Publish only after `scripts/demo_scenarios.py --all` is green on your machine and you replace placeholders with your repo URL.  
> **Language:** Russian article body intended for Habr; keep technical terms as in code.

## Заголовок (рабочий)

Self-hosted AI Hub для маленькой команды: модульный монолит, MCP beta, бюджеты и почему мы не обещаем GA

## Лид

Мы собираем **AI Hub Factory** — self-hosted платформу на ~5 человек: один continuum чата (Web / Telegram / VS Code), агенты, документы, интеграции и ops-контур. Это не «замена Cursor в облаке» и не enterprise SaaS с сертификатами. Ниже — как устроена архитектура, что реально работает с MCP, где лежат cost/privacy trade-offs, и какие грабли мы уже наступили.

## Архитектура одним абзацем

Модульный монолит: **один Docker Compose на хаб-инстанс**, доменные Python-пакеты (`core`, `llm`, `mcp_manager`, `skills`, `artifact_factory`, `integrations`, `ops`…), отдельные процессы только там, где это оправдано (API, worker, bot, web). Изоляция по умолчанию — **отдельные volume/env/порты на хаб**, плюс фильтры `hub_id` и частичный Postgres RLS. Мы **не** продаём multi-tenant SaaS «из коробки».

Стек по факту кода: FastAPI, Next.js, aiogram, OpenAI-compatible **ModelRouter** (опциональный LiteLLM *gateway* в compose — это не то же самое, что «везде litellm»), PostgreSQL, Redis/ARQ, VS Code extension. **pgvector в миграциях нет** — не обещайте RAG «из коробки», если вы его не дописали.

## MCP execution (честно: beta)

Путь: register MCP server → discover tools → **grant** → tool schema в chat loop (MCP SDK v2) → server-side re-check grant → audit.

Что это **не** значит:

- не GA;
- session pool / OAuth / sandbox для MCP ещё дожимаются;
- любой STDIO MCP — это **исполняемый недоверенный код** рядом с хабом.

Доказательство в репозитории: `tests/test_mcp_chat_loop.py`, статус в `GET /api/v1/product/capabilities` → `mcp: beta`.

## Cost / privacy trade-offs

- **Cost-first:** дешёвые модели по умолчанию, hard budgets (`BudgetGuard` / UsageLedger), без выдуманных «экономим N%».
- **Privacy:** локальный VS Code bridge — код остаётся на машине пользователя; на API уходит минимальный контекст. Секреты — `instances/<id>/secrets.env`, не в git и не в prompt/tool result.
- Цена подхода: вы сами крутите Postgres/Redis/бэкапы; ошибочный restore-path в старых доках мы уже выровняли под `backup.sh`/`restore.sh`.

## Lessons learned

1. **Честный capabilities API** спасает от маркетингового вранья быстрее, чем README.  
2. Characterization tests перед распилом god-модулей (`chat.py`) — дешевле, чем «большой рефакторинг».  
3. Ops-агент без allowlisted runbooks — путь к shell-из-модели в prod; у нас L0–L4 и kill switch.  
4. RLS без `app.hub_id` на worker — landmine (TD-001); не маскируем.  
5. Документы и бэкапы врут чаще кода — сверяйте скрипты.

## Что попробовать

См. `docs/demo/README.md` и `uv run python scripts/demo_scenarios.py --all`.  
Матрица фич: `docs/features.md`. Уязвимости: `SECURITY.md`.

## Ограничения (обязательный блок)

Нет стриминга chat GA, нет signed releases как стандарта, нет compliance badges, MCP не GA, визуальный QA PPTX через LibreOffice опционален, performance baselines не опубликованы как маркетинг.

---

*Черновик. Перед публикацией: заменить URL репозитория, приложить 1–2 своих скрина после зелёных demo, не добавлять цифр без строки в `docs/engineering/PERFORMANCE_BASELINE.md`.*
