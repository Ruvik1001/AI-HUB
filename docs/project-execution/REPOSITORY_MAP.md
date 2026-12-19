# Repository map — Prompt 01

**English** | [Русский](REPOSITORY_MAP.ru.md)

Audited SHAs: AI-HUB `37fd50f38e98b45c66c237556fa716f50d70524e`, AI-HUB-IDE `d760f6f6b1e76a6f369519453417dde1d5849976`.

## 1. AI-HUB layout (actual tree)

Modular monolith. There is **no** `services/` directory.

```text
apps/api              FastAPI process :8000
apps/worker           ARQ worker (roles via AIHUB_WORKER_ROLE)
apps/bot              Telegram bot (HTTP client of API; no DB)
apps/web              Next.js :3000
apps/vscode-extension Factory extension ai-hub-factory 0.5.1
apps/local-bridge     workstation CLI, PROTOCOL_VERSION=1
apps/local-runtime    workstation process, loopback :8741
packages/core         config, DB, Alembic 0001–0010, RLS, observability primitives
packages/tasks        durable jobs, lease, outbox, inbox helpers
packages/llm, memory, agents, mcp_manager, skills, artifact_factory,
packages/integrations, ops, projects, channels, privacy, voice
deploy/docker         Compose + Dockerfiles
docs/ tests/ scripts/ ops/ instances/_template packaging/
```

Languages: Python 3.11+ (CI/Docker 3.12), TypeScript/JavaScript (Next 14.2.18, React 18.3.1). Package manager: uv workspace. License: MIT.

## 2. Deployable units

| Unit | Kind | Where it runs | Health | Failure impact | Data owner | Scale today | Tests |
|------|------|---------------|--------|----------------|------------|-------------|-------|
| API | process / image target `api` | Hub host/Compose | `/livez` `/startupz` `/readyz` `/health` `/metrics` | Chat, auth, MCP, artifacts, integrations unavailable | most `public` tables via packages | prod compose CPU/RAM limits; **not** proven multi-replica safe | pytest + CI python |
| Worker | process / target `worker` | Hub host/Compose | Redis TTL `aihub:worker:heartbeat`; **no HTTP** `/metrics` | queued jobs stall; API `/readyz` still 200 if DB up | `tasks`, outbox/inbox | role replicas in scale compose | job tests; worker HTTP health absent |
| Artifact image | target `artifact` (worker + LibreOffice) | optional | same as worker | visual QA path | files on volume; no artifacts metadata table in models | scale compose 4G | LibreOffice tests skipped unless installed |
| Bot | process | Hub host | process only | Telegram path | none (API) | single | no bot E2E in CI |
| Web | Next.js | Hub host | Next | UI | none | single | CI lint/build; Playwright not in CI |
| Migrate | one-shot | release/job | exit code | schema | Alembic | once | CI Alembic upgrade |
| MCP STDIO | sidecar image | started from API when policy allows | depends | hung tool can block chat | MCP tables | limited | some tests skip if sandbox blocks |
| Local Runtime | workstation process | user PC | `/health` `/ready` `/v1/version` | local inference only | `~/.aihub/local-runtime` | per machine | local-ai CI jobs |
| Local bridge | workstation CLI | user PC | n/a | local_* tools | workspace files | per machine | extension tests |
| Factory extension | VSIX candidate | VS Code | n/a | editor client | SecretStorage | n/a | Hub CI vscode-extension |

`/readyz` requires DB only. Redis and worker heartbeat are informational (`apps/api/src/ai_hub_api/routers/health.py`). Missing workers do **not** fail readiness closed.

## 3. Request-path coupling (failure domains)

These run **inside the API process**:

- MCP invoke: `apps/api/src/ai_hub_api/services/chat.py` and `routers/mcp.py` construct `McpManager`. Session pool is a process singleton (`packages/mcp_manager/.../session_pool.py`, `max_sessions=32`).
- Document/artifact tools: `ai_hub_agents.doc_tool` imported by chat.
- Integrations HTTP: `routers/integrations.py`.
- Coding sandbox default: process-local subprocess; Docker sandbox off unless `AIHUB_SANDBOX_ENABLED`.
- Device gateway registry: in-process (`packages/agents/.../device_gateway/registry.py`: “In-process … Durable DB optional later”).

Worker image `deploy/docker/Dockerfile.runtime` target `worker` runs `uv sync --package ai-hub-worker`. `apps/worker/pyproject.toml` depends on `ai-hub-core`, `ai-hub-tasks`, `ai-hub-llm`, `ai-hub-memory` only. Worker `main.py` **tries** to import `ai_hub_integrations.task_handlers` and swallows import failure. Role names `artifact` / `tools` / `coding` exist; registered handlers in `packages/tasks/.../handlers.py` are `echo`, `http_health`, `fail`, `transient`, `poison`, `cancel_aware`, `approval_gate`, plus dynamically registered integration handlers when the package is importable. There is no `artifact.*` / `mcp.*` handler in `HANDLERS`.

`extract_memory` ARQ function returns `status: unimplemented`.

## 4. Data, Redis, durable execution

PostgreSQL: single schema `public`. Runtime role `aihub_app` in prod/dev compose API `DATABASE_URL`. Migrate uses `aihub` superuser. RLS fail-closed since `0008`. Models include `memory_items` (JSON embedding, not pgvector) and no `artifacts` table.

Redis: ARQ delivery, worker heartbeat, rate limit, token revoke. Confirmed Hub tasks are stored in Postgres `tasks`. Redis is **not** the only store for confirmed tasks.

| Capability | Status | Evidence |
|------------|--------|----------|
| Lease / claim | implemented | `TaskService.claim`, `AIHUB_TASK_LEASE_SEC` default 120 |
| Heartbeat during long handler | partial | worker calls `heartbeat` once **before** `execute_claimed`; no concurrent heartbeat loop observed |
| Idempotency on create | implemented | `tasks.idempotency_key` |
| DLQ | implemented | task dead-letter fields + replay |
| Outbox | implemented | `task_outbox` |
| Inbox helpers | implemented as helpers | `begin_side_effect` / `ack_side_effect` exist; **no callers** outside `inbox.py` |
| Inbox on execute path | not wired | `execute_claimed` calls `run_handler` directly |
| Recovery | implemented | `recover_stale_tasks` cron |
| Fencing | implemented | `fencing_token` |

In-memory state that breaks multi-replica: `LINK_CODES` (`apps/api/.../state.py`), device gateway, MCP session pool, process metrics/tracing, several Redis-fallback dicts.

Auth paths `register` / `login` / refresh in `routers/auth.py` use `get_db` and query `users` **without** `set_hub_rls`. Authenticated routes set RLS in `get_current_user`. Seed path in `factory.py` **does** set RLS. Prod API `DATABASE_URL` is `aihub_app`. Live login on Postgres was **not** executed in this audit (Docker engine down). Treat as P0 suspected defect until a Postgres auth test exists.

## 5. Observability, backup, containers

- API Prometheus text at `/metrics`; worker has no HTTP metrics.
- Tracing is in-process; OpenTelemetry SDK is optional/not required.
- Compose does not ship Prometheus/Grafana/OTel collector.
- Prod compose: API read-only root, `cap_drop: ALL`, non-root uid 10001.
- Dev compose publishes 5432/6379/8000/3000.
- Secrets: `instances/_template/secrets.env.example`; real instance secrets gitignored.
- Backup scripts exist; CI restore drill passed on disposable DB (see BASELINE). Full Hub restore smoke is not part of that drill. Git evidence file still says NOT RUN.

## 6. AI-HUB-IDE layout

Overlay/downstream, **not** a vendored Code-OSS fork. Git has `product/`, `branding/`, `extensions/ai-hub`, `scripts/`, `channels/`, `UPSTREAM`. Upstream is fetched to gitignored `.cache/vscode`.

| Item | Actual |
|------|--------|
| Pin | `1.151.0` / `b0a88f1ae0e77a6c2f8c67a67ff4f514ab307a97` |
| Branding | `product/product.json` names `AI-HUB IDE`, protocol `aihub-ide`, telemetry false, gallery Open VSX, `updateUrl` empty |
| Icons/splash | `branding/` has README/DISCLAIMER only; no ICO/ICNS/PNG pack applied |
| Overlay CI | linux-x64 + windows-x64 overlay packages — **not** desktop installers |
| Desktop claimed | `build/platforms.json` → `desktop_installers.claimed: []` |
| IDE extension | `ai-hub.ai-hub` 0.5.4 with Local AI Manager client |
| Runtime lifecycle in IDE | HTTP client only; no spawn/install/uninstall of Runtime |
| Open VSX publish | documented; not published |
| Signing | scripts exist; no Authenticode/notarization evidence |
| Updater | signed-manifest unit tests; empty channel `releases`; no Electron updater loop evidence |

## 7. Target monorepo shape (proposal, not a move)

Keep one Git repo. Do **not** create empty `services/` folders. Map real processes:

| Deployment unit | Keep path | Boundary |
|-----------------|-----------|----------|
| API | `apps/api` | request/control plane; must stop hosting MCP/sandbox/artifact heavy work |
| Worker roles | `apps/worker` | durable jobs; image must install packages required by registered handlers |
| MCP runtime | new process or existing `Dockerfile.mcp-stdio` as the only STDIO host | API talks via versioned local API/queue |
| Artifact worker | `Dockerfile.runtime` target `artifact` | only after artifact handlers exist |
| Web / bot | existing | HTTP clients |
| Local Runtime / bridge | existing workstation apps | not Hub Compose services |
| Contracts | `docs/contracts` today | keep JSON contracts; no shared business mega-package |
| Migrations | `packages/core/alembic` | one cluster, owned tables, `aihub_app` runtime |

Import rule: apps may import packages; packages must not import apps; worker must not import `ai_hub_api`. Cross-process work goes through Postgres tasks + outbox or HTTP.

## 8. Documentation drift observed

- `docs/releases/KNOWN_LIMITATIONS.md` still says RLS can fail-open; migration `0008` is fail-closed.
- `docs/releases/RESTORE_DRILL_EVIDENCE.md` says NOT RUN; CI log for `37fd50f` shows drill OK.
- IDE `COMMERCIAL_ACCEPTANCE_REPORT.md` cites HEAD `b2494fc`; current IDE HEAD is `d760f6f`.
- Several engineering inventories lag test counts and Alembic head.

Canonical execution docs for this program live in `docs/project-execution/` in **this** repository and cover both remotes.
