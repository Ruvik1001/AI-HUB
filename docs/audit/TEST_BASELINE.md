# Test baseline — 2026-12-18

HEAD: `597af17c2f770d5a5e6118ca19d9fae1b0b59de5` · Branch: `main` · Working tree: clean

**Honesty rule:** commercial readiness is **not** claimed from unit pass rates.

---

## 1. Commands and results (reproducible)

### Python workspace

| # | Command | CWD | Exit | Result |
|---|---------|-----|------|--------|
| 1 | `uv run ruff check apps packages tests` | repo root | **0** | All checks passed |
| 2 | `.\.venv\Scripts\python.exe -m compileall -q apps packages` | repo root | **0** | OK |
| 3 | `.\.venv\Scripts\python.exe -m pytest tests/ -q --tb=line` | repo root | **0** | **161 passed, 1 skipped**, ~31.00s |
| 4 | `uv tree --depth 1` | repo root | **0** | Resolved 123 packages |

Notes:

- `uv run pytest` once failed: `uv trampoline failed to canonicalize script path` → used venv interpreter.
- `mypy`: **not installed** → typecheck **BLOCKED** in this environment.
- Skipped test (confirmed via `pytest -rs`): `tests/test_artifact_factory.py:139` — `SKIPPED LibreOffice not installed`.

### Web (`apps/web`)

| # | Command | Exit | Result |
|---|---------|------|--------|
| 5 | `npm run lint` | **0** | Warnings: `chat/page.tsx` and `tasks/page.tsx` exhaustive-deps; `layout.tsx` no-page-custom-font |
| 6 | `npx tsc --noEmit` | **0** | Clean |

### VS Code extension (`apps/vscode-extension`)

| # | Command | Exit | Result |
|---|---------|------|--------|
| 7 | `npx tsc --noEmit` | **0** | Clean |
| 8 | `npm test` (`compile` + `node --test out/test/*.test.js`) | **0** | **19 passed**, 0 failed |

---

## 2. Coverage by execution path (presence, not completeness)

| Path | Primary tests | Gap |
|------|---------------|-----|
| Chat + tools | `test_chat_*`, `test_tool_parse_and_approvals`, `test_orchestrator_limits` | No live multi-provider LLM |
| MCP chat loop | `test_mcp_chat_loop` (memory fixture + mock LLM) | No real STDIO/HTTP MCP E2E in CI here |
| MCP SSRF | `test_mcp_ssrf_blocked` (unit URL validator) | No redirect/DNS-rebind integration |
| Grants | allow/deny in `test_mcp_chat_loop` | No project_id; no revoke API test |
| Tenancy | `test_tenancy_leak`, `test_tenancy_operator`, `test_health_and_auth` | RLS GUC on worker untested; SQLite ≠ Postgres RLS |
| Skills | `test_skills_platform`, `test_skills_permissions` | Selection evals only; **no** HTTP integration for `/api/v1/skills*` |
| Artifacts | `test_artifact_factory` | Visual/LO optional; no adversarial OOXML fuzz |
| Tasks | `test_claim_recovery`, `test_task_recovery`, `test_durable_state`, `test_task_handlers`, `test_product_surface` | No multi-worker Redis chaos in this run |
| Policy | `test_policy_engine`, `test_sandbox_policy`, `test_ssh_security` | — |
| IDE webview | extension `test/markdown.test.ts`, host-actions | Next.js web Markdown/CSP untested |
| Deploy/backup | scripts exist | **Not executed** this audit |

---

## 3. Proposed new test cases (concrete)

### AuthZ / grants (Prompt 02)

1. `test_mcp_grant_project_scope_enforced` — grant with `project_id=A` must deny invoke when chat/project is B.
2. `test_mcp_grant_revoke_removes_catalog_and_invoke` — after revoke, catalog empty + invoke 403.
3. `test_mcp_grant_deny_overrides_allow_across_rows` — multiple grant rows; any deny wins.
3b. `test_mcp_null_scope_grant_is_hub_wide_or_rejected` — document intended policy; assert.
3c. `test_mcp_execute_risk_requires_approval_in_chat` — ToolSpec.requires_approval enforced before invoke.

### Network (Prompt 03)

4. `test_mcp_http_no_redirect_follow` — mock 302 to private IP → blocked / error (not fetched).
5. `test_mcp_http_dns_rebinding` — resolve public then connect to private (or mock) → fail closed.
6. `test_mcp_sse_redirect_policy` — document and assert SSE client behavior.

### STDIO (Prompt 04)

7. `test_stdio_command_not_allowlisted` — expect `stdio_command_denied`.
8. `test_stdio_process_terminates_after_discover` — no orphan PID after context exit.
9. `test_stdio_env_does_not_inherit_process_secrets` — parent `AWS_*` / `JWT_*` absent unless explicit.

### Reliability (Prompt 05)

10. `test_chat_mcp_catalog_failure_is_audited_not_silent` — inject discover exception → structured log/metric, not bare pass.
11. `test_mcp_invoke_timeout_surfaces_typed_error` — short timeout → `McpRuntimeError` code, not empty ok.

### Artifacts (Prompt 06)

12. `test_artifact_repair_loop_bounded` — factory/orchestrator stops after N failed QA attempts.
13. `test_qa_failed_blocks_attach_when_policy_strict` — optional fail-closed mode.
14. Marker job: `pytest -m libreoffice` in CI with soffice image.

### Skills (Prompt 07)

15. `test_skill_execution_eval_tool_trace` — fixture expects tool sequence / policy denials, not only selection IDs.
16. Negative: imported skill claiming elevated tools still denied by policy.

### Jobs (Prompt 08)

17. `test_recover_stale_tasks_respects_hub_id` — multi-hub DB fixture.
18. `test_worker_sets_rls_guc_before_query` — Postgres-only.
19. `test_cancel_during_running_lease` — cancel + claim interaction.
19b. `test_recover_stale_requeues_arq_job` — after lease expiry + cron, job is claimable without manual resume.
19c. `test_vscode_local_run_respects_hub_approval_policy` — contract once wired (R-19).

### Web / IDE

20. Web: CSP header or meta present on chat page; XSS fixtures for assistant Markdown.
21. Extension: large payload (>N MB) chat attach handling (already partially covered via `too_large` server flag — assert UI).

---

## 4. Tests not executed (and why)

| Item | Why |
|------|-----|
| `alembic upgrade` on Postgres | Destructive / env side effects; out of scope for baseline |
| Docker compose stack E2E | External services; not required for doc baseline |
| Live MCP HTTP/STDIO servers | Network + process side effects |
| `pytest -m libreoffice` with soffice | Binary may be absent; optional |
| Web `next build` | Heavier; lint+tsc sufficient for baseline signal |
| Provider live calls | Cost / secrets / non-determinism |

---

## 5. Residual test risk

Passing SQLite+mock suite **does not** prove Postgres RLS, Redis failover under load, or production MCP sandboxing. Treat green unit/integration as **necessary but insufficient** for release.
