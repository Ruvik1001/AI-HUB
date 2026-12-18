# Risk register — baseline 2026-12-18

HEAD: `597af17` · Status vocabulary: `CONFIRMED` | `ALREADY_FIXED` | `NOT_REPRODUCED` | `NEEDS_RUNTIME_TEST` | `BLOCKED`

Severity: **P0** release-blocker candidate · **P1** high · **P2** medium · **P3** low  
Likelihood / Impact: H / M / L

---

## Theme index → next prompts

| Theme | Status (headline) | Next prompt |
|-------|-------------------|-------------|
| project/tenant scope grants | **CONFIRMED** gaps | `02_MCP_AUTHZ_AND_GRANTS` |
| cross-project/cross-tenant resource access | **CONFIRMED** hub tests exist; project scope weak; RLS fail-open | `02`, `08` |
| MCP HTTP SSRF / redirect / DNS rebinding | **PARTIAL** — private IP blocked; rebind/SSE **NEEDS_RUNTIME** | `03_MCP_NETWORK_SECURITY` |
| STDIO isolation / env / cleanup | Allowlist **ALREADY_FIXED**; sandbox **NEEDS_RUNTIME** | `04_MCP_STDIO_SANDBOX` |
| tool timeout/cancel/size limits | Timeouts/abort **present**; size limits uneven | `05_MCP_RUNTIME_RELIABILITY` |
| MCP errors silently swallowed | **CONFIRMED** in chat catalog path | `05` |
| durable job state/idempotency/recovery | Core claim/lease **ALREADY_FIXED**; RETRY without re-enqueue **CONFIRMED** (R-18) | `08_DURABLE_JOBS_AND_RECOVERY` |
| artifact visual vs structural QA | Structural **present**; visual **CONFIRMED** weak | `06_ARTIFACT_VISUAL_QA` |
| bounded repair loop | **CONFIRMED** hints-only / unused `max_retries` | `06` |
| skill execution vs retrieval evals | **CONFIRMED** selection-only | `07_SKILLS_EXECUTION_EVALS` |
| WebView CSP / Markdown / large payload | Extension **ALREADY_FIXED**; Web CSP **CONFIRMED** missing | `09` / IDE follow-ups |
| release/deploy/backup/migration | Scripts exist; drills **NEEDS_RUNTIME** | `11_DEPLOYMENT_AND_RELEASE` |

---

## Register

### R-01 — MCP project-scoped grants not enforced

| Field | Value |
|-------|--------|
| Status | **ALREADY_FIXED** (2026-12-18 Prompt 02) |
| Severity | P1 |
| Likelihood | — |
| Impact | — |
| Evidence | `authz.grant_project_matches`; `McpGrantIn.project_id`; tests `test_project_grant_isolation_and_revoke` |
| Owner/module | `ai_hub_mcp_manager` |
| Remediation | Done |
| Test needed | Covered |
| Release blocker | No (for this item) |
| Next prompt | — |

### R-02 — No MCP grant revoke endpoint

| Field | Value |
|-------|--------|
| Status | **ALREADY_FIXED** (2026-12-18 Prompt 02) |
| Severity | P1 |
| Likelihood | — |
| Impact | — |
| Evidence | `DELETE /api/v1/mcp/grants/{id}` soft-revoke; `GET /api/v1/mcp/grants`; tests revoke + catalog hide |
| Owner/module | MCP API |
| Remediation | Done |
| Test needed | Covered |
| Release blocker | No |
| Next prompt | — |

### R-03 — Postgres RLS fail-open when `app.hub_id` unset; worker unset

| Field | Value |
|-------|--------|
| Status | **CONFIRMED** (code) |
| Severity | P0 (shared multi-hub Postgres) / P2 (dedicated DB per hub) |
| Likelihood | M (depends on deploy topology) |
| Impact | H (cross-hub row visibility if GUC missing) |
| Evidence | `0002_rls_hub_isolation.py` policy `OR current_setting(...) IS NULL`; `_set_hub_rls` only in `deps.get_current_user`; worker `run_task` uses raw sessions without GUC |
| Owner/module | `alembic/0002`, `deps.py`, `ai_hub_worker.main` |
| Remediation | Fail-closed policy (no NULL bypass); set GUC on every DB session including worker; integration test on Postgres |
| Test needed | Yes — Postgres-only |
| Release blocker | **Yes** if multiple hubs share one Postgres |
| Next prompt | `02` / `08` |

### R-04 — MCP HTTP DNS rebinding / redirect bypass

| Field | Value |
|-------|--------|
| Status | **ALREADY_FIXED** (2026-12-18 Prompt 03) — residual: compressed-bomb / invalid-TLS E2E optional |
| Severity | P1 |
| Likelihood | L after fix |
| Impact | H if bypassed |
| Evidence | `ai_hub_core.outbound_policy` + `PinIPAsyncTransport`; SSE factory; no global private bypass; tests `test_outbound_policy` / `test_mcp_network_security` |
| Owner/module | `outbound_policy`, `secure_http`, `sdk_runtime` |
| Remediation | Done in-app; keep edge egress firewall (see OUTBOUND_NETWORK_POLICY.md) |
| Test needed | Covered unit/integration; full TLS negative optional |
| Release blocker | No for app layer; deploy egress ACL still recommended |
| Next prompt | `04_MCP_STDIO_SANDBOX` |

### R-05 — STDIO process isolation / env leakage / cleanup

| Field | Value |
|-------|--------|
| Status | Allowlist **ALREADY_FIXED**; isolation/cleanup **NEEDS_RUNTIME_TEST** |
| Severity | P1 |
| Likelihood | M |
| Impact | H |
| Evidence | `stdio_policy` basename allowlist + metachar reject; `enabled_runtime` gate; `env` from config passed wholesale (`sdk_runtime` lines ~159–165); no cgroup/network namespace; cleanup = SDK context manager only |
| Owner/module | `stdio_policy.py`, `sdk_runtime.py` |
| Remediation | Filtered env allowlist; process group kill-on-cancel; optional sandbox profile |
| Test needed | Yes — cases 7–9 |
| Release blocker | **Yes** for untrusted STDIO servers |
| Next prompt | `04_MCP_STDIO_SANDBOX` |

### R-06 — Tool timeout / cancellation / size limits

| Field | Value |
|-------|--------|
| Status | **ALREADY_FIXED** (partial) / gaps **CONFIRMED** |
| Severity | P2 |
| Likelihood | M |
| Impact | M |
| Evidence | ModelRouter `request_timeout`, `max_tool_rounds`, `abort_check`; MCP `timeout` in config / httpx Timeout; chat attachment hex omit if `> 12_000_000`; MCP content size not globally capped in Hub wrapper |
| Owner/module | `ai_hub_llm.router`, `chat.py`, `sdk_runtime` |
| Remediation | Hard max on MCP content bytes; cancel propagates to STDIO kill |
| Test needed | Yes — case 11 |
| Release blocker | No (harden before large untrusted tools) |
| Next prompt | `05` |

### R-07 — MCP / catalog errors silently swallowed

| Field | Value |
|-------|--------|
| Status | **CONFIRMED** |
| Severity | P1 |
| Likelihood | H |
| Impact | M (false sense of “no MCP”; hides outages) |
| Evidence | `chat.py` `except Exception: mcp_granted_ids.clear()` with comment “MCP must not break chat”; `sdk_runtime._list_all_resources` `except Exception: pass`; list_prompts/resources log.debug only |
| Owner/module | `services/chat.py`, `sdk_runtime.py` |
| Remediation | Typed soft-fail with audit/metric/correlation; never empty `pass` on authz paths |
| Test needed | Yes — case 10 |
| Release blocker | No for security; **Yes** for operable MCP GA claim |
| Next prompt | `05_MCP_RUNTIME_RELIABILITY` |

### R-08 — Durable jobs idempotency / recovery

| Field | Value |
|-------|--------|
| Status | Core path **ALREADY_FIXED** (with tests); residual **CONFIRMED** |
| Severity | P2 |
| Likelihood | M |
| Impact | M |
| Evidence | `TaskService.claim` lease + attempts + completed short-circuit; `enqueue_task_job`; `recover_stale_tasks` cron; tests `test_claim_recovery`, `test_task_recovery`, `test_durable_state`; recovery query **not** hub-filtered; worker exception returns failed dict (good) but broad `except Exception` |
| Owner/module | `ai_hub_tasks`, `ai_hub_worker` |
| Remediation | Hub filter on recovery; RLS GUC; cancel-vs-running semantics tests |
| Test needed | Yes — cases 17–19 |
| Release blocker | No for single-hub; review for shared DB |
| Next prompt | `08_DURABLE_JOBS_AND_RECOVERY` |

### R-09 — Artifact visual QA vs structural QA

| Field | Value |
|-------|--------|
| Status | **CONFIRMED** (structural only by default) |
| Severity | P1 (docs/deck product claim) |
| Likelihood | H |
| Impact | M–H (bad customer artifacts) |
| Evidence | `quality.run_qa` model + OOXML checks; LibreOffice optional notes; `gates.py` admits call counts interim; docs/request-flow same |
| Owner/module | `artifact_factory` |
| Remediation | Mandatory preview pipeline in prod profile; CI soffice job |
| Test needed | Yes — LO marker + visual heuristics |
| Release blocker | **Yes** if marketing “visual QA” |
| Next prompt | `06_ARTIFACT_VISUAL_QA` |

### R-10 — Bounded repair loop not implemented in factory

| Field | Value |
|-------|--------|
| Status | **CONFIRMED** |
| Severity | P2 |
| Likelihood | H |
| Impact | M |
| Evidence | `ArtifactFactory.__init__(max_retries=2)` unused in `create()`; repair = `repair_hints` + chat draft/final prompt (`chat.py` deck_pass) |
| Owner/module | `artifact_factory.factory`, `chat.py`, `doc_tool.py` |
| Remediation | Server-side bounded re-render OR hard fail after N QA fails |
| Test needed | Yes — case 12–13 |
| Release blocker | No |
| Next prompt | `06` |

### R-11 — Skill evals are selection/retrieval, not execution

| Field | Value |
|-------|--------|
| Status | **CONFIRMED** |
| Severity | P2 |
| Likelihood | H |
| Impact | M (regressions in “skill worked” claims) |
| Evidence | `eval_runner.run_skill_evals` calls `select_skills` only; skills are prompt text (`trust.py` permissions advisory) |
| Owner/module | `ai_hub_skills` |
| Remediation | Execution eval harness: expected tools, denials, artifacts |
| Test needed | Yes — cases 15–16 |
| Release blocker | No for beta; **Yes** for “skills platform GA” |
| Next prompt | `07_SKILLS_EXECUTION_EVALS` |

### R-12 — WebView / Web CSP / Markdown / large payloads

| Field | Value |
|-------|--------|
| Status | Extension **ALREADY_FIXED**; Web **CONFIRMED** gap |
| Severity | P2 (ext) / P1 (web if rendering untrusted MD as HTML) |
| Likelihood | M |
| Impact | H if XSS |
| Evidence | `webviewHtml.ts` CSP + nonce; `markdown.ts` escape + `XSS_FIXTURES` tests pass (19/19); `apps/web` grep found **no** Content-Security-Policy / markdown sanitizer |
| Owner/module | `vscode-extension`, `apps/web` |
| Remediation | CSP headers on Next; sanitize assistant HTML; large payload UX |
| Test needed | Yes — case 20–21 |
| Release blocker | Extension: No; Web: review before exposing rich HTML |
| Next prompt | Observability/UI hardening / product surface |

### R-13 — Release / deployment / backup / migration coverage

| Field | Value |
|-------|--------|
| Status | Scripts **present**; drills **NEEDS_RUNTIME_TEST** |
| Severity | P1 |
| Likelihood | M |
| Impact | H (data loss / failed upgrade) |
| Evidence | `deploy/scripts/backup.sh`, `restore.sh`, `install.sh`, `update.sh`; Alembic 0001–0005; compose stack; **not executed** this audit |
| Owner/module | `deploy/` |
| Remediation | Documented restore drill; CI migrate-up/down on Postgres service |
| Test needed | Manual + CI |
| Release blocker | **Yes** before production data |
| Next prompt | `11_DEPLOYMENT_AND_RELEASE` |

### R-14 — Cross-hub access via application filters

| Field | Value |
|-------|--------|
| Status | **ALREADY_FIXED** at service layer (SQLite tests); RLS caveats in R-03 |
| Severity | P1 residual with R-03 |
| Likelihood | L if services used correctly |
| Impact | H |
| Evidence | `tests/test_tenancy_leak.py` Project/Task/Memory hub isolation; JWT hub mismatch rejected |
| Owner/module | services + auth |
| Remediation | Keep filters; fix RLS fail-open |
| Test needed | Extend to MCP grants/files |
| Release blocker | Coupled to R-03 |
| Next prompt | `02` |

### R-15 — MCP `requires_approval` / elevated risk not enforced at chat invoke

| Field | Value |
|-------|--------|
| Status | **ALREADY_FIXED** (2026-12-18 Prompt 02) |
| Severity | P1 |
| Likelihood | H |
| Impact | H (EXECUTE / EXTERNAL_SEND MCP tools can run without Hub approval gate) |
| Evidence | `manager.tool_specs_for_user` sets `ToolSpec.requires_approval` when risk ∈ {EXECUTE, EXTERNAL_SEND, PRODUCTION_CHANGE}; `chat._tool_exec` for `mcp.*` only runs `policy_engine.evaluate` + `invoke_namespaced` — **no** approval branch (unlike native tools via `execute_tool_call`) |
| Owner/module | `services/chat.py`, `mcp_manager.manager` |
| Remediation | Before invoke: if spec.requires_approval → REQUIRE_APPROVAL path / block until approved; add tests |
| Test needed | Yes — invoke EXECUTE-risk MCP without approval → denied or pending |
| Release blocker | **Yes** before untrusted MCP tools in Agent mode |
| Next prompt | `02_MCP_AUTHZ_AND_GRANTS` / `05` |

### R-16 — Null role+user MCP grant matches every caller; grants accumulate

| Field | Value |
|-------|--------|
| Status | **ALREADY_FIXED** (create path; 2026-12-18 Prompt 02) — legacy rows still match until rewritten |
| Severity | P1 |
| Likelihood | H (default API shape allows broad grants) |
| Impact | H within hub |
| Evidence | `_grant_matches`: if `g.role` and `g.user_id` both empty → return True for all; `set_grant` always INSERT (no upsert); no list/delete-grant API (see R-02) |
| Owner/module | `manager._grant_matches`, `set_grant`, `routers/mcp.py` |
| Remediation | Require role or user_id; upsert/replace semantics; list+revoke; reject hub-wide `*` without explicit flag |
| Test needed | Yes — null-scope grant + member invoke; duplicate POST grants |
| Release blocker | **Yes** for least-privilege ops |
| Next prompt | `02` |

### R-17 — STDIO env “secret filter” is a no-op

| Field | Value |
|-------|--------|
| Status | **CONFIRMED** |
| Severity | P2 |
| Likelihood | H if operators put secrets in `config.env` |
| Impact | M (secrets in child env; related to R-05) |
| Evidence | `sdk_runtime._with_client` stdio branch: `_looks_secret_key(...) or True` then overwrites `clean_env` with full `env` map — intentional pass-through, dead filter |
| Owner/module | `sdk_runtime.py` |
| Remediation | Real allow/deny env policy; never inherit parent process env implicitly |
| Test needed | Yes — TEST_BASELINE case 9 |
| Release blocker | No alone; bundled with `04_MCP_STDIO_SANDBOX` |
| Next prompt | `04` |

### R-18 — Stale-task recovery sets RETRY but does not re-enqueue ARQ

| Field | Value |
|-------|--------|
| Status | **CONFIRMED** |
| Severity | P1 |
| Likelihood | H after worker crash / lease expiry |
| Impact | M–H (tasks stuck until manual `/resume` or `/run`) |
| Evidence | `recover_stale_tasks` flips RUNNING→RETRY only; no `enqueue_task_job`; claim reclaim works only when something re-queues/runs |
| Owner/module | `ai_hub_worker.main.recover_stale_tasks`, `TaskService` |
| Remediation | On recover: enqueue ARQ job (idempotent) or document operator must call resume; test |
| Test needed | Yes — expire lease → cron → job appears in Redis/ARQ |
| Release blocker | **Yes** for unattended Multitask reliability |
| Next prompt | `08_DURABLE_JOBS_AND_RECOVERY` |

### R-19 — VS Code is not wired to Hub PendingApproval; `local_run` has no Hub approve

| Field | Value |
|-------|--------|
| Status | **CONFIRMED** |
| Severity | P1 |
| Likelihood | H for Agent/local_* workflows |
| Impact | H (PC-side execute without Hub approval channel) |
| Evidence | Extension uses device job poll + client `editReview` for diffs; Telegram has `telegram_approve`; no VS Code approve API client; `localTools.ts` `local_run` executes without Hub approval dialog |
| Owner/module | `apps/vscode-extension`, `approvals` / devices |
| Remediation | Surface PendingApproval in extension; gate `local_run` / high-risk tools |
| Test needed | Yes — extension/API contract for approve; deny path |
| Release blocker | **Yes** if VS Code Agent is a production channel |
| Next prompt | IDE/authz follow-up after `02` / `05` |

---

## Summary counts

| Status | Count (theme headlines + items) |
|--------|----------------------------------|
| CONFIRMED defect/gap | R-01–R-03, R-07, R-09–R-11, R-12(web), **R-15–R-19** |
| ALREADY_FIXED (with tests/code) | STDIO allowlist, task claim/lease core, hub service isolation tests, extension CSP/Markdown, MCP deny-by-default + SSRF unit |
| NEEDS_RUNTIME_TEST | R-04, R-05 isolation, R-13 drills |
| BLOCKED | mypy / full LO visual in this env |

**Supplement sources:** [Explore chat/MCP paths](9bcf1c1c-f9c5-462c-84a3-b81006deeae1), [Explore skills/artifacts/tasks/IDE](08ef7859-3a85-4d31-8663-d758bbf36296) — symbols re-checked in tree.

**Commercial readiness:** **not** declared. Unit/integration green is necessary, not sufficient.
