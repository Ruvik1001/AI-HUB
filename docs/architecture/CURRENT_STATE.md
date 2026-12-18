# Architecture — current state (baseline)

**Date:** 2026-12-18  
**Git:** `main` @ `597af17c2f770d5a5e6118ca19d9fae1b0b59de5` (clean)  
**Source of truth for this snapshot:** code + commands in [../audit/BASELINE_2026-12-18.md](../audit/BASELINE_2026-12-18.md).  
Prior `docs/engineering/CURRENT_STATE.md` is a related inventory; this file is the architecture-facing baseline after re-verification.

---

## 1. Shape

**Modular monolith** (uv workspace): one deployable API + worker + bot, shared packages, optional web/extension clients. Extraction of microservices is **not** indicated by current ADRs for size alone.

**Boundaries (Prompt 10):** package `api.py` facades, `ai_hub_core.ports` / adapters, import matrix (`scripts/check_architecture.py`), worker roles via `AIHUB_WORKER_ROLE`, C4 + ADRs under `docs/architecture/`.

```
apps/api          FastAPI — primary control plane
apps/worker       ARQ — durable tasks / recovery cron
apps/bot          Telegram (aiogram)
apps/web          Next.js 14 UI
apps/vscode-extension  Continuum chat + PC bridge
apps/local-bridge      Local privacy/path helpers CLI
packages/*        Domain libraries (core, llm, mcp_manager, …)
deploy/           Compose, scripts, ansible
```

**Data plane:** PostgreSQL (prod) · Redis/ARQ · hub file storage · per-instance `hub.yaml`/`secrets.env`.

---

## 2. Trust & tenancy model

| Layer | Mechanism | Verified? |
|-------|-----------|-----------|
| Auth | JWT access/refresh, bcrypt, jti revoke | Yes — code + tests |
| Hub binding | Token `hub_id` must match `Settings.hub_id` | Yes |
| App filters | Services take `hub_id` (+ user_id) | Yes — `test_tenancy_leak` |
| Postgres RLS | `app.hub_id` GUC + policies on tenant tables | Partial — **fail-open if GUC NULL**; worker unset |
| Project scope | Projects package exists; MCP grants **do not** enforce `project_id` | Gap CONFIRMED |

**Authority rule (product):** LLM output never grants tools. Policy engine + MCP `tool_allowed` re-check before invoke.

---

## 3. Request topology

See [../audit/EXECUTION_PATHS.md](../audit/EXECUTION_PATHS.md) for symbol chains.

High level:

1. All channels → `POST /api/v1/chat` continuum.
2. Fast path vs orchestrated phases (`should_orchestrate` / `phase_plan`).
3. Tools: native Hub allowlist + dynamic `mcp.<server>.<tool>` when granted.
4. Multitask may enqueue ARQ `run_task` with durable Task rows.

---

## 4. MCP subsystem

| Capability | State |
|------------|--------|
| SDK | Official `mcp` 2.x client |
| Transports | memory/fixture, STDIO (allowlisted + **sandbox** + `enabled_runtime`), Streamable HTTP, SSE |
| Discovery cache | `server.config["_discovered_tools"]` (+ Alembic 0003 fields) |
| AuthZ | Hub grants allow/deny; deny wins; project scope + soft revoke (Prompt 02) |
| Network | Shared outbound policy + pin-IP; MCP no redirects (Prompt 03) |
| STDIO sandbox | Production Docker/Podman fail-closed; `trusted_local_dev` opt-in only ([MCP_STDIO_SANDBOX.md](../security/MCP_STDIO_SANDBOX.md)) |
| Runtime lifecycle | States, timeouts, cancel, circuit breaker, discovery cache, taxonomy ([MCP_OPERATIONS.md](../integrations/MCP_OPERATIONS.md)); SDK pinned `mcp==2.3.0` |
| Honesty | STDIO without `enabled_runtime` returns unimplemented stub (not fake success); catalog failures surface correlation_id |

**Residual gaps:** long-lived MCP session pool; trusted worker binaries (LibreOffice/git/ffmpeg) not yet under same sandbox adapter; RLS fail-open (R-03).

---

## 5. Skills

Versioned prompt packages (`manifest.yaml` + `SKILL.md`). Selection is keyword/intent/budget. **Non-executable** as code; cannot expand permissions. Evals measure **selection**, not tool-execution success.

---

## 6. Artifacts

Typed Pydantic models → design system → OOXML/HTML/MD renderers → visual QA (geometry + optional vision) via isolated render pipeline (LibreOffice PDF + raster; CI stub PDF explicit) → bounded repair on typed models. Statuses: `structural_pass` / `visual_pass` / `render_failed` / `qa_skipped`. See [RENDERING_AND_VISUAL_QA.md](../artifacts/RENDERING_AND_VISUAL_QA.md).

---

## 7. Jobs

Task state machine with queued/running/retry/cancelled, lease heartbeat, max attempts, ARQ enqueue, stale recovery cron. Suitable foundation for durable work; harden multi-hub DB + RLS before shared-tenancy production.

---

## 8. Clients

| Client | Auth | Notes |
|--------|------|-------|
| Web | Bearer JWT | Lint warnings only; no CSP found in app source |
| VS Code | Login + stored tokens; device jobs | CSP + Markdown escaping tested |
| Telegram | Bot token + user link | Separate process |

---

## 9. Provider neutrality

Business tools/policy/MCP do not import vendor SDKs by name in domain packages reviewed. LLM access is OpenAI-compatible HTTP via ModelRouter / env base URLs; optional LiteLLM **compose** service — confirm runtime wiring per instance (not assumed GA).

---

## 10. Deploy / migrate

| Piece | Path |
|-------|------|
| Compose | `deploy/docker/docker-compose.yml` (+ prod overlay) |
| Install/update | `deploy/scripts/install.sh`, `update.sh` |
| Backup/restore | `backup.sh` (pg_dump), `restore.sh` |
| Migrations | Alembic `0001`…`0005` under `packages/core` |

Drills not run in this baseline.

---

## 11. Architectural uncertainties (ADR candidates)

1. **Shared vs dedicated Postgres per hub** — decides whether R-03 (RLS fail-open) is P0.
2. **Project as hard authz boundary** vs hub-only — MCP grants incomplete.
3. **MCP trust tiers** — memory-only vs allowlisted STDIO vs internet HTTP.
4. **Artifact quality gate** — advisory QA vs fail-closed delivery.
5. **Skills roadmap** — remain prompt packs vs sandboxed executors (would need new ADR).

Do not bury these choices in code; write ADRs before large changes (`10_ARCHITECTURE_BOUNDARIES`).

---

## 12. Baseline quality signal (not readiness)

- Ruff: pass  
- Pytest: 161 passed, 1 skipped  
- Web tsc/lint: pass (warnings)  
- Extension tests: 19 passed  

→ Engineering baseline established. → **Not** commercial launch approval.
