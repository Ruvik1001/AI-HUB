# Инвентаризация текущего состояния

**Дата аудита:** 2026-12-18  
**Дерево:** рабочая копия `AI-HUB` (`main` + локальный uncommitted ignore tmp в `.gitignore` при наличии)  
**Метод:** поиск символов/путей + read-only аудиты субагентов + доказательства локальных команд (см. [QUALITY_BASELINE.ru.md](QUALITY_BASELINE.ru.md)).  
**Ограничение:** без массового рефакторинга во время этого аудита.

Метки статуса: `implemented` | `partial` | `experimental` | `stub/unimplemented` | `documented-only`.

---

## 1. Структура репозитория

| Область | Путь | Заметки |
|------|------|--------|
| Workspace | `pyproject.toml`, `uv.lock` | uv workspace, Python ≥3.11 |
| Apps | `apps/api`, `worker`, `bot`, `web`, `vscode-extension`, `local-bridge` | Отдельные процессы / клиенты |
| Packages | `core`, `llm`, `memory`, `mcp_manager`, `skills`, `artifact_factory`, `integrations`, `ops`, `agents`, `projects`, `tasks`, `channels`, `privacy`, `voice` | Доменные пакеты |
| Deploy | `deploy/docker/*`, `deploy/scripts/*`, `deploy/ansible/*` | Compose + install/update |
| Product docs | `docs/*.md` + `*.ru.md` | Компактный двуязычный набор |
| Engineering docs | `docs/engineering/` | Этот аудиторский набор |
| Tests | `tests/` (25 модулей) | В основном SQLite + LLM_MOCK |
| Migrations | `packages/core/alembic/versions/0001_initial.py`, `0002_rls_hub_isolation.py` | |

---

## 2. Точки входа

| Процесс | Entry | Запуск |
|---------|--------|--------|
| API | `apps/api/src/ai_hub_api/main.py` → `factory.create_app()` | uvicorn / `Dockerfile.api` |
| Worker | `apps/worker/src/ai_hub_worker/main.py` `WorkerSettings` | `arq ai_hub_worker.main.WorkerSettings` |
| Bot | `apps/bot/src/ai_hub_bot/main.py` | `python -m ai_hub_bot.main` |
| Web | `apps/web` Next App Router | `npm run dev/build` |
| VS Code | `apps/vscode-extension` → `out/extension.js` | `tsc` / vsce |
| Local bridge CLI | `aihub-bridge` → `apps/local-bridge/.../cli.py` | Typer CLI |

**API routers** (смонтированы в `factory.py`): health, auth, agents, chat, memory, projects, tasks, mcp, operator, usage, secrets, telegram, devices, prefs, platform, product.

**Путь chat:** `routers/chat.py` → `services/chat.py` (+ `chat_session_mode`, `chat_tool_matrix`, `chat_craft_intent`, `chat_pass_merge`). Soft complexity: `scripts/complexity_soft_check.py`.

**Integrations:** `packages/integrations` + Alembic `0004` (`integration_connections`, `webhook_events`, `sync_cursors`). GitHub E2E (mock); вертикали Linear / Google Calendar / Meeting. Доки: `docs/integrations.ru.md`.

**Ops / Incidents:** `packages/ops` + Alembic `0005` (`ops_incidents`, `ops_telemetry_events`). Ingest Sentry/OTel/Alertmanager/CI, allowlisted runbooks L0–L4, kill switch, acceptance sims. Доки: `docs/ops.ru.md`. Router: `ops` в `factory.py`.

---

## 3. Матрица подсистем

### 3.1 Core / auth / tenancy / privacy / audit / budgets

| Capability | Статус | Доказательства |
|------------|--------|----------|
| JWT auth, bcrypt, refresh | **implemented** | `packages/core/.../auth.py`, `routers/auth.py` |
| Hub-scoped services (`hub_id`) | **implemented** | models + services filter |
| Postgres RLS | **partial** | `0002_rls_hub_isolation.py`; GUC в `deps.get_current_user`; **не** на worker / login |
| Audit write | **implemented** | `audit.write_audit` |
| Audit read API/UI | **stub/unimplemented** | нет reader routes |
| Privacy redaction / path allow | **implemented** | `packages/privacy`, используется devices/local-bridge |
| USD budgets / usage ledger | **implemented** | `ai_hub_llm` BudgetGuard + UsageLedger |
| Commercial quotas / feature flags | **documented-only** | `HubConfig.features` не используется в Python |
| Rate limit | **partial** | только login (`rate_limit.py`) |

### 3.2 LLM / ModelRouter / tool calling

| Capability | Статус | Доказательства |
|------------|--------|----------|
| OpenAI-compatible chat + tool rounds | **implemented** | `packages/llm/.../router.py` |
| Provider chain (RouterAI / QCode / compatible base URLs) | **partial** | env-driven httpx; **пакет `litellm` не установлен** (`import litellm` → False) |
| Provider circuit catalog | **implemented** | `list_providers_status` + circuit в chain; Anthropic native не заявлен |
| Tool markup recovery | **implemented** | `tool_parse.py` |
| Streaming chat API | **stub / not GA** | product capabilities; только sync `POST /api/v1/chat` |

### 3.3 Hub-native tools (chat loop)

| Capability | Статус | Доказательства |
|------------|--------|----------|
| web_fetch, http_request, hub files, doc_create, media_*, skills_*, memory_save, local_*, device_deliver, telegram_send, ssh_* | **implemented** | `chat.py` tools_full + `ssh_tool.execute_tool_call` |
| Policy default-deny | **implemented** | `policy_engine.py` |
| Operator structured SSH | **implemented** | `ssh_tool.py`, tests |
| Coding Docker sandbox | **experimental** | `sandbox.py`, off by default |

### 3.4 MCP (обновлено 2026-12-18)

| Capability | Статус | Доказательства |
|------------|--------|----------|
| Official MCP Python SDK | **implemented** | `mcp>=2.3,<3` в `mcp_manager`; `sdk_runtime.py` |
| Templates / register / grants / discover / invoke | **implemented** | `manager.py`, `routers/mcp.py` |
| Memory fixture transport | **implemented** | `fixtures.echo_server`; E2E `tests/test_mcp_chat_loop.py` |
| STDIO (allowlisted) | **partial** | sandbox fail-closed + session pool; live container E2E NOT RUN |
| Streamable HTTP / SSE | **partial** | SDK path + SSRF policy; OAuth UI не сделан |
| MCP tools в LLM `tools` array чата | **implemented** | `chat.py` merges granted `ToolSpec.to_openai()` |
| Long-lived session pool / worker sandbox | **implemented (beta)** | owner-task pool; Docker adapter unit; dind NOT RUN |
| Web Tools admin | **partial** | discover/grant/enable/delete + catalog |
| Agent `mcp_grants` YAML field | **stub** | всё ещё не используется; Hub grants DB — SoT |

### 3.5 Skills / agents / phase planner

| Capability | Статус | Доказательства |
|------------|--------|----------|
| Skill packages (`manifest.yaml` + `SKILL.md`) | **implemented** | `skills_catalog/first_party/` + overlays |
| Keyword + intent selection (без per-turn LLM) | **implemented** | `selection.py`; limit ≤8, не жёстко capped at 3 |
| Progressive bind + applied_skills reasons | **implemented** | `chat.py` + `progressive.py` |
| Trust / lifecycle / aliases / presets | **implemented** | `trust.py`, `lifecycle.py` (approve + eval), quarantine |
| Dep cycles / version pins | **implemented** | `deps.py` + selection warnings |
| Supply-chain size/hash/revoke | **implemented** | import validate; no package code exec |
| tools skills_list / skills_apply | **implemented** | только advisory text; без расширения authz |
| SkillManifest validation при load | **implemented** | loader + permissions + trust gates |
| Eval fixtures + dashboard API | **implemented** | selection+execution; `/skills` UI; live chat E2E NOT RUN |
| Agents catalog + route_agent | **implemented** | `agents/catalog.py` |
| Phase plan orchestration | **implemented** | `phase_plan.py` + chat branch |
| Builtin agent `skills=[agent_id]` | **partial** | часто нет matching skill file |

### 3.6 Documents / PPTX / DOCX

| Capability | Статус | Доказательства |
|------------|--------|----------|
| doc_create formats (md/html/csv/docx/gost_docx/pptx) | **implemented** | tool → Artifact Factory (ADR-006) |
| Typed content models + multi-theme design system | **implemented** | `packages/artifact_factory` |
| Renderers `python-pptx` / `python-docx` | **implemented** | legacy hand OOXML через `AIHUB_ARTIFACT_LEGACY=1` |
| Structural QA + QA companions | **implemented** | ZIP/model checks; доставляется `.qa.json` |
| Deck/doc gates | **partial** | `artifact_factory.gates` (counts промежуточные; предпочтительна QA) |
| Brand/media tools | **implemented** | `media_tool.py` |
| LibreOffice PDF / thumbnail QA | **partial** | опционально при `soffice` + env; CI marker `libreoffice` |
| Golden PPTX/DOCX evals (≥10 каждый) | **implemented** | `evals/golden/` + `test_artifact_factory.py` |
| Dedicated artifact tests | **implemented** | `tests/test_artifact_factory.py` + golden ≥10 pptx/docx |

### 3.7 Tasks / worker / projects

| Capability | Статус | Доказательства |
|------------|--------|----------|
| Task claim/lease FSM | **implemented** | `packages/tasks/service.py` |
| Handlers echo / http_health / fail | **implemented** | `handlers.py` |
| ARQ worker run_task | **implemented** | `worker/main.py` |
| extract_memory job | **stub/unimplemented** | returns unimplemented |
| Multitask chat → Task | **partial** | создаёт task с `handler: echo` |
| Projects CRUD + indexer | **implemented** | sync в API; meta string говорит «worker» (mismatch) |

### 3.8 Channels / VS Code / Web / Bot

| Capability | Статус | Доказательства |
|------------|--------|----------|
| Continuum conversations | **implemented** | chat + ConversationService |
| Telegram bot | **implemented** | `bot/main.py` (~1148); **нет CI tests** |
| Device job poll `local_*` | **implemented** | `devices.py`, `local_jobs.py`, extension |
| VS Code chat UI | **improved (0.5.1)** | Markdown+CSP; tool cards; agent select; no tokens in DOM; unit+CSS fixtures |
| Pending edits | **partial** | write-then-review; accept keeps disk |
| local-bridge serve-stdio | **implemented (FS)** | versioned JSON protocol; без shell/MCP claim |
| Web shell | **partial** | Next pages; chat ~597 lines; secrets test stub |

### 3.9 Deploy / CI / backup

| Capability | Статус | Доказательства |
|------------|--------|----------|
| Compose config (dev) | **implemented** | CI validates `docker-compose.yml` |
| install.sh default services | **partial** | только postgres/redis/api (не full stack) |
| backup.sh / restore.sh | **partial** | pg_dump vs доки про tarball volumes |
| CI python/web/compose | **implemented** | ruff, pytest, alembic (GH), gitleaks, pip-audit, web build |
| Extension/bot/E2E в CI | **stub** | отсутствует |

### 3.10 Мёртвый / дублирующий код

| Элемент | Статус | Доказательства |
|------|--------|----------|
| `_monolith_snapshot.py` (~2046 lines) | dead duplicate | ruff-excluded; не импортируется `main.py` |

---

## 4. Переразмеренные модули (число строк, PowerShell `Measure-Object`)

| Строк | Путь |
|------:|------|
| 2046 | `apps/api/src/ai_hub_api/_monolith_snapshot.py` |
| 1313 | `apps/api/src/ai_hub_api/services/chat.py` |
| ~870 | `apps/vscode-extension/src/chatPanel.ts` (HTML извлечён) |
| ~1300 | `packages/agents/.../doc_tool.py` (legacy OOXML + thin factory facade; TD-007) |
| 1148 | `apps/bot/src/ai_hub_bot/main.py` |
| 1042 | `apps/api/src/ai_hub_api/routers/telegram.py` |
| ~400 | `apps/vscode-extension/src/extension.ts` (+ `bridge.ts` / `localTools.ts`) |
| 629 | `packages/agents/src/ai_hub_agents/ssh_tool.py` |
| 597 | `apps/web/app/chat/page.tsx` |
| 587 | `packages/llm/src/ai_hub_llm/router.py` |

---

## 5. Таблицы DB (из `models.py`)

`users`, `audit_logs`, `conversations`, `messages`, `usage_records`, `memory_items`, `projects`, `tasks`, `mcp_servers`, `mcp_grants`, `device_sessions`.

**Гипотеза:** в prod часто = один hub на Postgres database; multi-hub-on-one-DB + незаданный `app.hub_id` — случай риска RLS.

---

## 6. Несоответствия док ↔ код (высокий сигнал)

| Док | Код | Launch pass (2026-12-18) |
|-----|------|--------------------------|
| Architecture «LiteLLM» / pgvector | ModelRouter; нет pgvector migrations | README + architecture EN/RU вычищены |
| формулировка `tenant_id` | `hub_id` | Исправлено в architecture |
| Health LiteLLM/Telegram | `/livez` `/readyz` `/health` = DB+Redis | deploy.md / deploy.ru.md исправлены |
| Backup tarball vs pg_dump | `backup.sh` / `restore.sh` | operations + deploy выровнены |
| Дрейф версии extension | `package.json` `0.5.1` | Предпочитать package.json как source |

Страница публичной честности: [docs/features.ru.md](../features.ru.md).

---

## 7. Заметки по зависимостям / SDK

- `ai-hub-mcp-manager` — путь MCP **SDK v2** используется для chat при grant (`tests/test_mcp_chat_loop.py`); всё ещё **beta** (pool/OAuth/sandbox неполные).
- `ai-hub-llm` — OpenAI-compatible HTTP ModelRouter; опциональный Compose LiteLLM *gateway* config — не то же, что зависимость от Python-пакета `litellm`.

---

## 8. MCP can / cannot (обновлено)

**Можно (beta):** регистрировать серверы; discover; grants; merge выданных tools в chat tool loop; server-side grant re-check; audit; STDIO когда enabled.

**Нельзя / not GA:** заявлять MCP GA; полный OAuth MCP UX; считать MCP servers trusted; worker-driven MCP как основной путь; live container E2E без PASS.

### Почему доки/деки могут быть слабыми несмотря на presentation skill

Skills — **неисполняемый prompt text**. Gates считают вызовы `doc_create` / fetch, не визуальное качество. Renderer — hand-rolled OOXML с ограниченными layouts. Нет PDF/image QA. Planner может обрезать skill text; качество payload модели варьируется.

### VS Code extension (0.5.1)

Host split: `bridge.ts`, `localTools.ts`, `messages.ts`, `markdown.ts`, `version.ts`, `statusBar.ts`. Webview assets в `media/webview/` с CSP nonce (без inline scripts). Agent select + attachment chip + overflow toolbar. Осталось: `@vscode/test-electron` smoke, SSE streaming когда Hub expose, опциональные TreeViews.

### God modules / безопасная стратегия split

См. §4. Split без breaking changes: сначала characterization tests; извлечь чистые helpers (tool matrix, deck gates, OOXML builders, webview assets) за стабильные API `execute_tool_call` / `POST /chat` / extension activate; удалить `_monolith_snapshot.py` после подтверждения неиспользования.

### Опасно для автономии 24/7

Незаданный RLS GUC на worker (dedicated path hardened); MCP STDIO live container E2E NOT RUN; открытая shared registration; default/weak secrets; нет visual/production post-checks; multitask → echo handler; неограниченные tool rounds только soft-capped; нет Temporal-class durable ops. Free-form local shell выключен в production (typed ops).

### Минимальный E2E, доказывающий ценность платформы первым

**Гипотеза (продукт):** Owner в VS Code Agent mode + online bridge: попросить Hub найти символ через `local_grep`, применить небольшой patch с видимым Accept/Reject и подтвердить сообщение continuum в Web — со строкой budget на Usage. Вторично: Telegram link + тот же continuum. Отложить MCP-in-chat и visual PPTX QA, пока этот путь не зелёный под CI.