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
| Packages | `core`, `llm`, `memory`, `mcp_manager`, `skills`, `agents`, `projects`, `tasks`, `channels`, `privacy`, `voice` | Domain packages |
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

**Chat path:** `routers/chat.py` → `services/chat.py` (orchestration god module).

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
| Provider circuit catalog | **partial** | `providers.py` not fully driving chat chain |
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
| STDIO (allowlisted) | **partial** | `enabled_runtime` + `stdio_policy`; per-call Client (no pool yet) |
| Streamable HTTP / SSE | **partial** | SDK path + SSRF policy; OAuth UI not done |
| MCP tools in chat LLM `tools` array | **implemented** | `chat.py` merges granted `ToolSpec.to_openai()` |
| Long-lived session pool / worker sandbox | **partial / next** | reconnect-on-each-call; no Docker sandbox yet |
| Web Tools admin | **partial** | discover/grant/enable/delete + catalog |
| Agent `mcp_grants` YAML field | **stub** | still unused; Hub grants DB is SoT |

### 3.5 Skills / agents / phase planner

| Capability | Status | Evidence |
|------------|--------|----------|
| Skill catalog MD/YAML load | **implemented** | `packages/skills/.../catalog.py` |
| Keyword `SKILL_TRIGGERS` + suggest(limit=3) | **implemented** | same |
| Prompt bind into system | **implemented** | `chat.py` |
| skills_list / skills_apply tools | **implemented** | return playbook text |
| SkillManifest validation at load | **partial** | `permissions.py` + tests only; not called by loader |
| Agents catalog + route_agent | **implemented** | `agents/catalog.py` |
| Phase plan orchestration | **implemented** | `phase_plan.py` + chat branch |
| Builtin agent `skills=[agent_id]` | **partial** | often no matching skill file |

### 3.6 Documents / PPTX / DOCX

| Capability | Status | Evidence |
|------------|--------|----------|
| doc_create formats (md/html/csv/docx/gost_docx/pptx) | **implemented** | `doc_tool.py` (~1233 lines) |
| Hand-rolled OOXML (no python-pptx) | **implemented** | zipfile + XML fragments |
| Deck/doc gates (tool call counts) | **partial** | `chat.py`; not visual QA |
| Brand/media tools | **implemented** | `media_tool.py` |
| Render-to-PDF / image QA | **stub/unimplemented** | none found |
| Dedicated doc_tool tests | **stub** | no `test_doc_*.py` |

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
| VS Code chat UI | **partial** | `chatPanel.ts` (~1248); textContent only; no streaming |
| Pending edits | **partial** | write-then-review; accept keeps disk |
| local-bridge serve-stdio | **stub** | CLI banner only |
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
| 1248 | `apps/vscode-extension/src/chatPanel.ts` |
| 1233 | `packages/agents/src/ai_hub_agents/doc_tool.py` |
| 1148 | `apps/bot/src/ai_hub_bot/main.py` |
| 1042 | `apps/api/src/ai_hub_api/routers/telegram.py` |
| 654 | `apps/vscode-extension/src/extension.ts` |
| 629 | `packages/agents/src/ai_hub_agents/ssh_tool.py` |
| 597 | `apps/web/app/chat/page.tsx` |
| 587 | `packages/llm/src/ai_hub_llm/router.py` |

---

## 5. DB tables (from `models.py`)

`users`, `audit_logs`, `conversations`, `messages`, `usage_records`, `memory_items`, `projects`, `tasks`, `mcp_servers`, `mcp_grants`, `device_sessions`.

**Hypothesis:** production often = one hub per Postgres database; multi-hub-on-one-DB + unset `app.hub_id` is the RLS risk case.

---

## 6. Doc ↔ code mismatches (high signal)

| Doc | Code |
|-----|------|
| Architecture “LiteLLM” / pgvector | No `litellm` / no pgvector in models/migrations |
| Architecture localMcp sidecar | Real path: device poll + in-extension FS/shell |
| `tenant_id` wording | Code uses `hub_id` |
| Health checks LiteLLM/Telegram | `/health` = DB + Redis (+ honesty fields) |
| Backup restore tarball story | `backup.sh` = SQL dump; restore semantics differ |
| Remote project “index on worker” | Index runs in API thread |
| Extension `0.4.9` vs `EXT_VERSION 0.4.8` | `package.json` vs `extension.ts` |

Aligned (good): MCP experimental / not in chat — `docs/request-flow.md` matches code.

---

## 7. Dependency / SDK notes

- `ai-hub-mcp-manager` depends on `ai-hub-core`, `httpx`, `pydantic` — **not** official `mcp` SDK.
- `ai-hub-llm` depends on `httpx` + `pydantic` — OpenAI-compatible HTTP, **not** LiteLLM library.
- Before adopting MCP SDK v2 or LiteLLM: read migration guides; pin major; add characterization tests. **Not done in this audit** (research-only).

---

## 8. Answers required by the audit brief

### What MCP can / cannot do

**Can:** register servers; grants; REST invoke; templates; optional STDIO when `enabled_runtime`; honest unimplemented default; audit deny/invoke.

**Cannot:** appear as LLM tools in chat; discover tools via Hub API; keep sessions; HTTP/SSE transports; worker-driven MCP; Web invoke UI; use agent `mcp_grants` in chat.

### Why discovery/invocation skip the chat loop

`chat.py` builds a fixed Hub `tools_full` list and dispatches only via `execute_tool_call`. No import of `McpManager`, no merge of MCP schemas into `ModelRouter.chat(..., tools=)`, no `mcp.*` branch in the tool executor. Policy anticipates `mcp.*` for a future path. Product decision/docs also treat MCP as separate admin surface.

### Why docs/decks can be poor despite presentation skill

Skills are **non-executable prompt text**. Gates count `doc_create` / fetch calls, not visual quality. Renderer is hand-rolled OOXML with limited layouts. No PDF/image QA. Planner may truncate skill text; model payload quality varies.

### Why VS Code UI suffers / what to split

`chatPanel.ts` mixes host logic + ~482-line inline HTML/CSS/JS; `textContent` (no Markdown); blocking chat POST; version drift; pending-edit UX vs immediate writes. Split: ChatViewProvider, slash/admin/send modules, `media/chat.js` (+ CSS), `localTools` / `jobPolling` from `extension.ts`.

### God modules / safe split strategy

See §4. Split without breaking changes: characterization tests first; extract pure helpers (tool matrix, deck gates, OOXML builders, webview assets) behind stable `execute_tool_call` / `POST /chat` / extension activate APIs; delete `_monolith_snapshot.py` after confirming unused.

### Dangerous for 24/7 autonomy

Unset RLS GUC on worker; `local_run` shell with regex deny only; MCP STDIO arbitrary binary when enabled; open shared registration; default/weak secrets; no visual/production post-checks; multitask → echo handler; unbounded tool rounds only soft-capped; no Temporal-class durable multi-step ops beyond Task claim/lease.

### Minimal E2E that proves platform value first

**Hypothesis (product):** Owner in VS Code Agent mode + online bridge: ask Hub to locate a symbol via `local_grep`, apply a small patch with Accept/Reject visible, and confirm continuum message in Web — with budget line on Usage. Secondary: Telegram link + same continuum. Defer MCP-in-chat and visual PPTX QA until that path is green under CI.
