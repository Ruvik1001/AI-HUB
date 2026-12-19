# Gap analysis — Prompt 01

**English** | [Русский](GAP_ANALYSIS.ru.md)

Audited SHAs: AI-HUB `37fd50f`, AI-HUB-IDE `d760f6f`. Each item is classified as: **defect**, **missing implementation**, **missing evidence**, **platform limit**, or **owner decision**.

Priority: P0 blocks safe use or commercial claim; P1 required for the master-contract product; P2 quality/docs; P3 polish.

## P0

### G-P0-01 Auth vs fail-closed RLS

| Field | Value |
|-------|--------|
| Type | defect (code path) + missing evidence (no live Postgres login test in this audit) |
| Component | `apps/api/src/ai_hub_api/routers/auth.py`; `packages/core/alembic/versions/0008_rls_fail_closed.py`; prod Compose `DATABASE_URL` as `aihub_app` |
| Evidence | login/register query `users` via `get_db` without `set_hub_rls`. Policy requires `app.hub_id`. Seed path **does** set RLS. Local Docker engine was down; CI RLS job does not call `/api/v1/auth/login`. |
| Risk | Prod login/register can return empty/fail after fail-closed RLS if the API uses `aihub_app`. |
| Fix | Set hub RLS on unauthenticated auth transactions (settings hub id); add Postgres test that logs in as `aihub_app`. |
| Depends | none |
| Acceptance | `pytest` login/register/refresh on live Postgres with `aihub_app` PASS; sqlite tests remain. |
| Compat | no API field change |

### G-P0-02 MCP / artifacts / coding / device gateway share API process

| Field | Value |
|-------|--------|
| Type | missing implementation (isolation) |
| Component | `apps/api/.../chat.py`, `routers/mcp.py`, `packages/mcp_manager`, `packages/agents/device_gateway`, coding sandbox |
| Evidence | imports and in-process session pool / registry |
| Risk | hung MCP or sandbox can stall or crash the Hub request process |
| Fix | strangler: move STDIO MCP and sandbox to isolated processes; API keeps authz + enqueue |
| Depends | G-P1-03 worker package graph |
| Acceptance | kill MCP/sandbox process; `/livez` and login still succeed |
| Compat | keep `/api/v1` MCP routes; execution becomes async/proxied |

### G-P0-03 No claimed desktop IDE installer; artifacts folder missing

| Field | Value |
|-------|--------|
| Type | missing implementation + missing evidence |
| Component | `AI-HUB-IDE/build/platforms.json`; `build-metadata/ELECTRON_INSTALLER_STATUS.md`; `AI-HUB-COMPONENTS/artifacts/` |
| Evidence | `claimed: []`; last installer success false (MSB8040); artifacts directory absent |
| Risk | user cannot install a branded desktop IDE from a verified installer |
| Fix | green Electron build on CI runners; clean VM smoke; copy installer + VSIX + checksums to `artifacts/` |
| Depends | overlay branding completeness (P1) |
| Acceptance | installer file exists; install/launch/uninstall smoke PASS; SHA-256 recorded |
| Compat | overlay packages remain developer artifacts |

## P1

### G-P1-01 Two extensions, three version numbers

| Field | Value |
|-------|--------|
| Type | defect (product identity / compatibility docs) |
| Component | `AI-HUB/apps/vscode-extension/package.json` `0.5.1`; IDE `0.5.4`; contract `0.5.4`; IDE CHANGELOG `0.5.3` |
| Evidence | manifests + contract files |
| Risk | wrong client installed; support matrix lies |
| Fix | declare one supported IDE client (`ai-hub.ai-hub`); Factory extension either aligned or explicitly a separate product; sync CHANGELOG and matrices |
| Depends | owner decision on Factory vs IDE extension |
| Acceptance | contract, both READMEs, and VSIX version match the declared client |
| Compat | keep `0.5.3` as previousSupported only if still tested |

### G-P1-02 Worker image may omit integration handlers

| Field | Value |
|-------|--------|
| Type | defect |
| Component | `apps/worker/pyproject.toml`; `Dockerfile.runtime` worker target; `apps/worker/.../main.py` |
| Evidence | worker deps exclude `ai-hub-integrations`; import failure is swallowed |
| Risk | `github_issue_draft_pr` jobs fail as unknown handler in the worker container |
| Fix | declare runtime deps for handlers the worker image claims; fail startup if a role requires a missing package |
| Depends | none |
| Acceptance | worker container executes `github_issue_draft_pr` fixture; startup fails if package missing |
| Compat | additive |

### G-P1-03 Inbox not on execute path; long-job heartbeat incomplete

| Field | Value |
|-------|--------|
| Type | missing implementation |
| Component | `packages/tasks/src/ai_hub_tasks/service.py` `execute_claimed`; `inbox.py`; worker `run_task` |
| Evidence | inbox helpers have no external callers; heartbeat once before execute; default lease 120s |
| Risk | duplicate side effects; long jobs reclaimed |
| Fix | wrap non-idempotent handlers with inbox; periodic heartbeat while handler runs |
| Depends | none |
| Acceptance | duplicate delivery test returns prior inbox result; handler longer than lease stays claimed |
| Compat | additive checkpoint fields OK |

### G-P1-04 Multi-replica API state

| Field | Value |
|-------|--------|
| Type | missing implementation |
| Component | `LINK_CODES`, device gateway registry, MCP pool |
| Evidence | in-process dicts; registry docstring |
| Risk | link codes and device sessions break behind two API replicas |
| Fix | persist link codes and device sessions in Redis/Postgres with TTL |
| Depends | G-P0-02 for MCP pool |
| Acceptance | two API processes; link code issued on A redeemed on B |
| Compat | additive |

### G-P1-05 `/readyz` ignores worker/Redis

| Field | Value |
|-------|--------|
| Type | defect (ops contract) |
| Component | `apps/api/.../health.py` |
| Evidence | readyz fails only on DB |
| Risk | load balancer sends traffic while jobs cannot run |
| Fix | production profile: readyz fails if Redis or worker heartbeat missing; keep `/livez` independent |
| Depends | none |
| Acceptance | stop Redis; `/readyz` 503; `/livez` 200 |
| Compat | operators must use `/livez` for restart |

### G-P1-06 IDE branding assets and Runtime lifecycle

| Field | Value |
|-------|--------|
| Type | missing implementation |
| Component | `AI-HUB-IDE/branding/`; `localRuntimeClient.ts` |
| Evidence | no icon pack; no Runtime spawn/install |
| Risk | looks like unbranded Code-OSS; Local AI unusable unless Runtime preinstalled |
| Fix | apply original icons; add detect/start/stop with user consent |
| Depends | Runtime packaging on Hub |
| Acceptance | window/icon smoke; Runtime start from IDE on clean profile |
| Compat | loopback API stays |

### G-P1-07 Releases, signing, Open VSX, update feed

| Field | Value |
|-------|--------|
| Type | missing implementation + platform/credentials |
| Component | empty GitHub Releases; `updateUrl: ""`; channel `releases: []`; Open VSX not published |
| Evidence | `gh release list` empty; product.json |
| Risk | no installable signed distribution |
| Fix | preview unsigned GitHub Release after gates; Stable only with signing secrets |
| Depends | G-P0-03 |
| Acceptance | release assets + SHA-256; unsigned labeled unsigned |
| Compat | n/a |

### G-P1-08 Test gaps vs master contract

| Field | Value |
|-------|--------|
| Type | missing evidence |
| Component | CI vs required levels |
| Evidence | default pytest sqlite+mock; Playwright not in CI; bot E2E absent; installer smoke absent; live LLM skipped; chaos drills documented NOT RUN |
| Risk | green CI overstates readiness |
| Fix | add live Postgres auth test; ARQ integration without `AIHUB_SKIP_ARQ` for a subset; installer smoke job; keep skips visible |
| Depends | Docker on runners (already on GH) |
| Acceptance | new jobs fail closed; skipped ≠ passed in reports |
| Compat | n/a |

### G-P1-09 Worker has no HTTP health

| Field | Value |
|-------|--------|
| Type | missing implementation |
| Component | `apps/worker` |
| Evidence | no `/livez` `/metrics` in worker package |
| Risk | orchestrator cannot probe worker independently of Redis TTL |
| Fix | small health HTTP or documented file/Redis probe with Compose healthcheck |
| Depends | none |
| Acceptance | Compose healthcheck fails when worker loop is wedged |
| Compat | additive |

## P2

### G-P2-01 Stale limitation and restore docs

| Field | Value |
|-------|--------|
| Type | defect (docs vs code) |
| Component | `docs/releases/KNOWN_LIMITATIONS.md`; `RESTORE_DRILL_EVIDENCE.md`; IDE commercial report HEAD |
| Evidence | RLS fail-open sentence; restore NOT RUN vs CI `RESTORE_DRILL_OK`; IDE report HEAD `b2494fc` |
| Risk | operators follow wrong safety notes |
| Fix | update EN/RU docs to match code and CI; do not claim full Hub restore from drill_marker |
| Acceptance | `check_docs_ru.py`; content review |
| Compat | n/a |

### G-P2-02 `extract_memory` unimplemented

| Field | Value |
|-------|--------|
| Type | missing implementation |
| Component | `apps/worker/.../main.py` |
| Evidence | returns `unimplemented` |
| Risk | callers may enqueue a no-op job |
| Fix | implement or stop advertising the function |
| Acceptance | either real extraction test or function removed from WorkerSettings |
| Compat | if removed, document |

### G-P2-03 Data ownership docs drift

| Field | Value |
|-------|--------|
| Type | defect (docs) |
| Component | `docs/engineering/DATA_OWNERSHIP.md` vs `models.py` |
| Evidence | docs mention `memories`/`artifacts`; models have `memory_items` and no artifacts table |
| Fix | align ownership doc to models |
| Acceptance | table list equals ORM |
| Compat | n/a |

### G-P2-04 Observability stack not deployed

| Field | Value |
|-------|--------|
| Type | missing implementation |
| Component | compose; in-process metrics |
| Evidence | no Prometheus/OTel collector in compose |
| Fix | optional compose profile for metrics scrape |
| Acceptance | scrape `/metrics` from a collector container |
| Compat | additive |

### G-P2-05 Restore drill is marker-only; alembic seed 0009

| Field | Value |
|-------|--------|
| Type | missing evidence + defect in drill script |
| Component | `deploy/scripts/restore_drill.sh` |
| Evidence | CI duration 13s; script seeds alembic `0009` |
| Fix | migrate to head in drill or assert head `0010`; add post-restore API smoke when stack is up |
| Acceptance | drill asserts current Alembic head |
| Compat | n/a |

### G-P2-06 Branch protection absent

| Field | Value |
|-------|--------|
| Type | owner decision / process |
| Component | GitHub `main` on both repos |
| Evidence | protection API 404 |
| Risk | accidental force-less but direct pushes; no required checks |
| Fix | owner enables protection + required CI |
| Acceptance | protection GET 200 with required checks |
| Compat | n/a |

### G-P2-07 IDE UI i18n and extension README copy

| Field | Value |
|-------|--------|
| Type | missing implementation + defect |
| Component | no `package.nls.json`; `extensions/ai-hub/README.md` still Factory-oriented |
| Evidence | IDE audit |
| Fix | nls EN/RU; rewrite extension README |
| Acceptance | marketplace/docs strings match package identity |
| Compat | n/a |

### G-P2-08 Local Python 3.11 vs CI 3.12

| Field | Value |
|-------|--------|
| Type | missing evidence on this PC |
| Component | workstation vs CI |
| Evidence | local 3.11.9; CI 3.12 |
| Fix | run local baseline on 3.12 when available |
| Acceptance | same pytest command on 3.12 |
| Compat | n/a |

## P3

### G-P3-01 Un-awaited AsyncMock warning

| Field | Value |
|-------|--------|
| Type | defect (test hygiene) |
| Component | `tests/test_mcp_security_regression.py` / `audit.py` |
| Evidence | pytest warning |
| Fix | await or use real session in that test |
| Acceptance | warning gone |
| Compat | n/a |

### G-P3-02 GitHub Packages inventory blocked

| Field | Value |
|-------|--------|
| Type | missing evidence |
| Component | `gh api user/packages` |
| Evidence | HTTP 403 missing `read:packages` |
| Fix | owner grants scope or confirms no packages |
| Acceptance | package list retrieved or documented empty with permission |
| Compat | n/a |

### G-P3-03 macOS / ARM not claimed

| Field | Value |
|-------|--------|
| Type | platform limit + owner decision |
| Component | `platforms.json` unsupported list |
| Evidence | no notarization credentials, no ARM runners |
| Fix | keep unclaimed until smoke exists |
| Acceptance | do not add to `claimed` without VM smoke |
| Compat | n/a |

### G-P3-04 `default-settings.json` not applied

| Field | Value |
|-------|--------|
| Type | missing implementation |
| Component | `AI-HUB-IDE/product/default-settings.json` |
| Evidence | no apply script references it |
| Fix | wire into apply-product or delete unused file |
| Acceptance | built tree contains expected defaults or file removed |
| Compat | n/a |

## Requirement snapshot

| Requirement | Current status | Evidence | Priority | Planned iteration | Acceptance test |
|-------------|----------------|----------|----------|-------------------|-----------------|
| Independent Hub processes | PARTIAL | API/worker/bot/web exist; MCP still in API | P0 | Prompt 02 | failure isolation test |
| Failure isolation MCP/sandbox/artifacts | NOT_IMPLEMENTED | in-process API calls | P0 | Prompt 02 | kill sidecar, API livez |
| Auth under fail-closed RLS | IMPLEMENTED_NOT_VERIFIED | code path gap; no live login test | P0 | Prompt 03 | Postgres login as `aihub_app` |
| Durable jobs in Postgres | PARTIAL | tasks/outbox/lease yes; inbox unused; heartbeat partial | P1 | Prompt 02/03 | duplicate delivery + long job |
| API contracts documented | PARTIAL | `/api/v1` + HUB_IDE_CONTRACT; version drift | P1 | Prompt 05 | contract check + matrix |
| Data ownership documented | PARTIAL | RLS present; ownership doc drift | P2 | Prompt 03 | doc vs models |
| CI gates green on audited SHA | VERIFIED | Hub 50415007468; IDE 50415706741 / 50415706621 | P0 | keep | same SHA workflows |
| Local sqlite pytest | VERIFIED | 574 passed, 3 skipped | P1 | keep | pytest markers |
| IDE branded product.json | PARTIAL | names applied; icons missing | P1 | Prompt 04 | built product.json + icon smoke |
| Desktop install/update/uninstall | NOT_IMPLEMENTED | claimed `[]`; installer fail | P0 | Prompt 04 | VM smoke checklist |
| VSIX build | IMPLEMENTED_NOT_VERIFIED | package scripts exist; artifacts folder empty | P1 | Prompt 05/07 | `vsce package` + install |
| GitHub releases | NOT_IMPLEMENTED | no tags, no releases | P1 | Prompt 06 | release URL + checksums |
| Local artifacts on this PC | NOT_IMPLEMENTED | directory missing | P0 | Prompt 07 | files exist + SHA-256 |
| Deployment kit | NOT_IMPLEMENTED | not in this audit’s deliverable set as shipped kit | P1 | Prompt 08 | staging deploy |
| EN/RU docs | PARTIAL | sibling files exist; several stale | P2 | each iteration | `check_docs_ru.py` |
| Signing / attestation | BLOCKED | no evidence of signing credentials in repo | P1 | Prompt 06 | signature verify or unsigned label |

## Category split

**Actual defects:** G-P0-01 (auth RLS path), G-P1-01 (version identity), G-P1-02 (worker deps), G-P1-05 (readyz), G-P2-01/03 (stale docs), G-P2-05 (drill alembic seed), G-P3-01 (test warning).

**Missing implementation:** isolation, inbox/heartbeat, multi-replica state, worker HTTP health, desktop installer, icons, Runtime lifecycle, releases, extract_memory, observability stack, default-settings apply.

**Missing evidence:** live Postgres auth, live Hub↔IDE E2E, installer VM smoke, Playwright/bot E2E, live LLM, full Hub restore, local 3.12 re-run, Packages list.

**Platform limits:** macOS notarization absent; Windows Spectre libs on the audited local VS install; Docker engine down on this PC during audit; GitHub token lacks `read:packages`.

**Owner decisions:** branch protection; Factory vs IDE extension product line; Stable signing credentials; whether macOS/ARM are in scope.
