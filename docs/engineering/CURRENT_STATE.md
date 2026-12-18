# Current state inventory

**Audit date:** 2026-12-18  
**Tree:** working copy of `AI-HUB` (`main` + local uncommitted `.gitignore` tmp ignore if present)  
**Method:** symbol/path search + subagent read-only audits + local command evidence (see [QUALITY_BASELINE.md](QUALITY_BASELINE.md)).  
**Constraint:** no mass refactor during this audit.

Status labels: `implemented` | `partial` | `experimental` | `stub/unimplemented` | `documented-only`.

---

## 1. Repository shape

| Area | Path | Notes |
|------|------|--------|
| Workspace | `pyproject.toml`, `uv.lock` | uv workspace, Python ≥3.11 |
| Apps | `apps/api`, `worker`, `bot`, `web`, `vscode-extension`, `local-bridge` | Separate processes / clients |
| Packages | `core`, `llm`, `memory`, `mcp_manager`, `skills`, `artifact_factory`, `integrations`, `ops`, `agents`, `projects`, `tasks`, `channels`, `privacy`, `voice` | Domain packages |
| Deploy | `deploy/docker/*`, `deploy/scripts/*`, `deploy/ansible/*` | Compose + install/update |
| Product docs | `docs/*.md` + `*.ru.md` | Lean bilingual set |
| Engineering docs | `docs/engineering/` | This audit set |
| Tests | `tests/` (25 modules) | Mostly SQLite + LLM_MOCK |
| Migrations | `packages/core/alembic/versions/0001_initial.py`, `0002_rls_hub_isolation.py` | |

---

## 2. Entry points

| Process | Entry | Start |
|---------|--------|--------|
| API | `apps/api/src/ai_hub_api/main.py` → `factory.create_app()` | uvicorn / `Dockerfile.api` |
| Worker | `apps/worker/src/ai_hub_worker/main.py` `WorkerSettings` | `arq ai_hub_worker.main.WorkerSettings` |
| Bot | `apps/bot/src/ai_hub_bot/main.py` | `python -m ai_hub_bot.main` |
| Web | `apps/web` Next App Router | `npm run dev/build` |
| VS Code | `apps/vscode-extension` → `out/extension.js` | `tsc` / vsce |
| Local bridge CLI | `aihub-bridge` → `apps/local-bridge/.../cli.py` | Typer CLI |

**API routers** (mounted in `factory.py`): health, auth, agents, chat, memory, projects, tasks, mcp, operator, usage, secrets, telegram, devices, prefs, platform, product.

**Chat path:** `routers/chat.py` → `services/chat.py` (+ `chat_session_mode`, `chat_tool_matrix`, `chat_craft_intent`, `chat_pass_merge`). Soft complexity: `scripts/complexity_soft_check.py`.

**Integrations:** `packages/integrations` + Alembic `0004` (`integration_connections`, `webhook_events`, `sync_cursors`). GitHub E2E (mock); Linear / Google Calendar / Meeting verticals. Docs: `docs/integrations.md`.

**Ops / Incidents:** `packages/ops` + Alembic `0005` (`ops_incidents`, `ops_telemetry_events`). Sentry/OTel/Alertmanager/CI ingest, L0–L4 allowlisted runbooks, kill switch, acceptance sims. Docs: `docs/ops.md`. Router: `ops` in `factory.py`.

---

## 3. Subsystem matrix

### 3.1 Core / auth / tenancy / privacy / audit / budgets

| Capability | Status | Evidence |
|------------|--------|----------|
| JWT auth, bcrypt, refresh | **implemented** | `packages/core/.../auth.py`, `routers/auth.py` |
| Hub-scoped services (`hub_id`) | **implemented** | models + services filter |
| Postgres RLS | **partial** | `0002_rls_hub_isolation.py`; GUC set in `deps.get_current_user`; **not** set on worker / login |
| Audit write | **implemented** | `audit.write_audit` |
| Audit read API/UI | **stub/unimplemented** | no reader routes |
| Privacy redaction / path allow | **implemented** | `packages/privacy`, used by devices/local-bridge |
| USD budgets / usage ledger | **implemented** | `ai_hub_llm` BudgetGuard + UsageLedger |
| Commercial quotas / feature flags | **documented-only** | `HubConfig.features` unused in Python |
| Rate limit | **partial** | login only (`rate_limit.py`) |

### 3.2 LLM / ModelRouter / tool calling

| Capability | Status | Evidence |
|------------|--------|----------|
| OpenAI-compatible chat + tool rounds | **implemented** | `packages/llm/.../router.py` |
| Provider chain (RouterAI / QCode / compatible base URLs) | **partial** | env-driven httpx; **no `litellm` package installed** (`import litellm` → False) |
| Provider circuit catalog | **implemented** | `list_providers_status` + circuit drives chain; Anthropic native not claimed |
| Tool markup recovery | **implemented** | `tool_parse.py` |
| Streaming chat API | **stub / not GA** | product capabilities; sync `POST /api/v1/chat` only |

### 3.3 Hub-native tools (chat loop)

| Capability | Status | Evidence |
|------------|--------|----------|
| web_fetch, http_request, hub files, doc_create, media_*, skills_*, memory_save, local_*, device_deliver, telegram_send, ssh_* | **implemented** | `chat.py` tools_full + `ssh_tool.execute_tool_call` |
| Policy default-deny | **implemented** | `policy_engine.py` |
| Operator structured SSH | **implemented** | `ssh_tool.py`, tests |
| Coding Docker sandbox | **experimental** | `sandbox.py`, off by default |

### 3.4 MCP (updated 2026-12-18)

| Capability | Status | Evidence |
|------------|--------|----------|
| Official MCP Python SDK | **implemented** | `mcp>=2.3,<3` in `mcp_manager`; `sdk_runtime.py` |
| Templates / register / grants / discover / invoke | **implemented** | `manager.py`, `routers/mcp.py` |
| Memory fixture transport | **implemented** | `fixtures.echo_server`; E2E `tests/test_mcp_chat_loop.py` |
| STDIO (allowlisted) | **partial** | sandbox fail-closed + session pool; live container E2E NOT RUN |
| Streamable HTTP / SSE | **partial** | Streamable HTTP + SSRF; SSE legacy one-shot; OAuth UI not done |
| MCP tools in chat LLM `tools` array | **implemented** | `chat.py` merges granted `ToolSpec.to_openai()` |
| Long-lived session pool / worker sandbox | **implemented (beta)** | owner-task pool; Docker adapter unit-tested; dind NOT RUN |
| Web Tools admin | **partial** | discover/grant/enable/delete + catalog |
| Agent `mcp_grants` YAML field | **stub** | still unused; Hub grants DB is SoT |

### 3.5 Skills / agents / phase planner

| Capability | Status | Evidence |
|------------|--------|----------|
| Skill packages (`manifest.yaml` + `SKILL.md`) | **implemented** | `skills_catalog/first_party/` + overlays |
| Keyword + intent selection (no per-turn LLM) | **implemented** | `selection.py`; limit ≤8, not hard-capped at 3 |
| Progressive bind + applied_skills reasons | **implemented** | `chat.py` + `progressive.py` |
| Trust / lifecycle / aliases / presets | **implemented** | `trust.py`, `lifecycle.py` (approve needs eval), quarantine |
| Dep cycles / version pins | **implemented** | `deps.py` + selection warnings |
| Supply-chain size/hash/revoke | **implemented** | import validate; no package code exec |
| skills_list / skills_apply tools | **implemented** | advisory text only; no authz expansion |
| SkillManifest validation at load | **implemented** | loader + permissions + trust gates |
| Eval fixtures + dashboard API | **implemented** | selection+execution suites; `/skills` UI; live chat E2E NOT RUN |
| Agents catalog + route_agent | **implemented** | `agents/catalog.py` |
| Phase plan orchestration | **implemented** | `phase_plan.py` + chat branch |
| Builtin agent `skills=[agent_id]` | **partial** | often no matching skill file |

### 3.6 Documents / PPTX / DOCX

| Capability | Status | Evidence |
|------------|--------|----------|
| doc_create formats (md/html/csv/docx/gost_docx/pptx) | **implemented** | tool → Artifact Factory (ADR-006) |
| Typed content models + multi-theme design system | **implemented** | `packages/artifact_factory` |
| Renderers `python-pptx` / `python-docx` | **implemented** | legacy hand OOXML via `AIHUB_ARTIFACT_LEGACY=1` |
| Structural QA + QA companions | **implemented** | ZIP/model checks; `.qa.json` delivered |
| Deck/doc gates | **partial** | `artifact_factory.gates` (counts interim; QA preferred) |
| Brand/media tools | **implemented** | `media_tool.py` |
| LibreOffice PDF / thumbnail QA | **partial** | optional if `soffice` + env; CI marker `libreoffice` |
| Golden PPTX/DOCX evals (≥10 each) | **implemented** | `evals/golden/` + `test_artifact_factory.py` |
| Dedicated artifact tests | **implemented** | `tests/test_artifact_factory.py` + golden ≥10 pptx/docx |

### 3.7 Tasks / worker / projects

| Capability | Status | Evidence |
|------------|--------|----------|
| Task claim/lease FSM | **implemented** | `packages/tasks/service.py` |
| Handlers echo / http_health / fail | **implemented** | `handlers.py` |
| ARQ worker run_task | **implemented** | `worker/main.py` |
| extract_memory job | **stub/unimplemented** | returns unimplemented |
| Multitask chat → Task | **partial** | creates task with `handler: echo` |
| Projects CRUD + indexer | **implemented** | sync in API; meta string says “worker” (mismatch) |

### 3.8 Channels / VS Code / Web / Bot

| Capability | Status | Evidence |
|------------|--------|----------|
| Continuum conversations | **implemented** | chat + ConversationService |
| Telegram bot | **implemented** | `bot/main.py` (~1148); **no CI tests** |
| Device job poll `local_*` | **implemented** | `devices.py`, `local_jobs.py`, extension |
| VS Code chat UI | **improved (0.5.1)** | Markdown+CSP; tool cards; agent select; no tokens in DOM; unit+CSS fixtures |
| Pending edits | **partial** | write-then-review; accept keeps disk |
| local-bridge serve-stdio | **implemented (FS)** | versioned JSON protocol; no shell/MCP claim |
| Web shell | **partial** | Next pages; chat ~597 lines; secrets test stub |

### 3.9 Deploy / CI / backup

| Capability | Status | Evidence |
|------------|--------|----------|
| Compose config (dev) | **implemented** | CI validates `docker-compose.yml` |
| install.sh default services | **partial** | postgres/redis/api only (not full stack) |
| backup.sh / restore.sh | **partial** | pg_dump vs docs claiming tarball volumes |
| CI python/web/compose | **implemented** | ruff, pytest, alembic (GH), gitleaks, pip-audit, web build |
| Extension/bot/E2E in CI | **stub** | absent |

### 3.10 Dead / duplicate code

| Item | Status | Evidence |
|------|--------|----------|
| `_monolith_snapshot.py` (~2046 lines) | dead duplicate | ruff-excluded; not imported by `main.py` |

---

## 4. Oversized modules (line counts, PowerShell `Measure-Object`)

| Lines | Path |
|------:|------|
| 2046 | `apps/api/src/ai_hub_api/_monolith_snapshot.py` |
| 1313 | `apps/api/src/ai_hub_api/services/chat.py` |
| ~870 | `apps/vscode-extension/src/chatPanel.ts` (HTML extracted) |
| ~1300 | `packages/agents/.../doc_tool.py` (legacy OOXML + thin factory facade; TD-007) |
| 1148 | `apps/bot/src/ai_hub_bot/main.py` |
| 1042 | `apps/api/src/ai_hub_api/routers/telegram.py` |
| ~400 | `apps/vscode-extension/src/extension.ts` (+ `bridge.ts` / `localTools.ts`) |
| 629 | `packages/agents/src/ai_hub_agents/ssh_tool.py` |
| 597 | `apps/web/app/chat/page.tsx` |
| 587 | `packages/llm/src/ai_hub_llm/router.py` |

---

## 5. DB tables (from `models.py`)

`users`, `audit_logs`, `conversations`, `messages`, `usage_records`, `memory_items`, `projects`, `tasks`, `mcp_servers`, `mcp_grants`, `device_sessions`.

**Hypothesis:** production often = one hub per Postgres database; multi-hub-on-one-DB + unset `app.hub_id` is the RLS risk case.

---

## 6. Doc ↔ code mismatches (high signal)

| Doc | Code | Launch pass (2026-12-18) |
|-----|------|--------------------------|
| Architecture “LiteLLM” / pgvector | ModelRouter; no pgvector migrations | README + architecture EN/RU scrubbed |
| `tenant_id` wording | `hub_id` | Fixed in architecture |
| Health LiteLLM/Telegram | `/livez` `/readyz` `/health` = DB+Redis | deploy.md / deploy.ru.md fixed |
| Backup tarball vs pg_dump | `backup.sh` / `restore.sh` | operations + deploy aligned |
| Extension version drift | `package.json` `0.5.1` | Prefer package.json as source |

Public honesty page: [docs/features.md](../features.md).

---

## 7. Dependency / SDK notes

- `ai-hub-mcp-manager` — MCP **SDK v2** path used for chat when granted (`tests/test_mcp_chat_loop.py`); still **beta** (pool/OAuth/sandbox incomplete).
- `ai-hub-llm` — OpenAI-compatible HTTP ModelRouter; optional Compose LiteLLM *gateway* config is not the same as depending on the `litellm` Python package.

---

## 8. MCP can / cannot (updated)

**Can (beta):** register servers; discover; grants; merge granted tools into chat tool loop; server-side grant re-check; audit; STDIO when enabled.

**Cannot / not GA:** claim MCP GA; durable session pool; full OAuth MCP UX; treat MCP servers as trusted; worker-driven MCP as primary path.

### Why docs/decks can be poor despite presentation skill

Skills are **non-executable prompt text**. Gates count `doc_create` / fetch calls, not visual quality. Renderer is hand-rolled OOXML with limited layouts. No PDF/image QA. Planner may truncate skill text; model payload quality varies.

### VS Code extension (0.5.1)

Host split: `bridge.ts`, `localTools.ts`, `messages.ts`, `markdown.ts`, `version.ts`, `statusBar.ts`. Webview assets in `media/webview/` with CSP nonce (no inline scripts). Agent select + attachment chip + overflow toolbar. Remaining: `@vscode/test-electron` smoke, SSE streaming when Hub exposes it, optional TreeViews.

### God modules / safe split strategy

See §4. Split without breaking changes: characterization tests first; extract pure helpers (tool matrix, deck gates, OOXML builders, webview assets) behind stable `execute_tool_call` / `POST /chat` / extension activate APIs; delete `_monolith_snapshot.py` after confirming unused.

### Dangerous for 24/7 autonomy

Unset RLS GUC on worker (dedicated path hardened); MCP STDIO live container E2E NOT RUN; open shared registration; default/weak secrets; no visual/production post-checks; multitask → echo handler; unbounded tool rounds only soft-capped; no Temporal-class durable multi-step ops beyond Task claim/lease. Local free-form shell disabled in production (typed ops).

### Minimal E2E that proves platform value first

**Hypothesis (product):** Owner in VS Code Agent mode + online bridge: ask Hub to locate a symbol via `local_grep`, apply a small patch with Accept/Reject visible, and confirm continuum message in Web — with budget line on Usage. Secondary: Telegram link + same continuum. Defer MCP-in-chat and visual PPTX QA until that path is green under CI.
