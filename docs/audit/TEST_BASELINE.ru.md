# Базовая линия тестов — 2026-12-18

HEAD: `597af17c2f770d5a5e6118ca19d9fae1b0b59de5` · Branch: `main` · Working tree: clean

**Правило честности:** коммерческая готовность **не** заявляется по pass rate юнит-тестов.

---

## 1. Команды и результаты (воспроизводимо)

### Python workspace

| # | Command | CWD | Exit | Result |
|---|---------|-----|------|--------|
| 1 | `uv run ruff check apps packages tests` | repo root | **0** | All checks passed |
| 2 | `.\.venv\Scripts\python.exe -m compileall -q apps packages` | repo root | **0** | OK |
| 3 | `.\.venv\Scripts\python.exe -m pytest tests/ -q --tb=line` | repo root | **0** | **161 passed, 1 skipped**, ~31.00s |
| 4 | `uv tree --depth 1` | repo root | **0** | Resolved 123 packages |

Заметки:

- `uv run pytest` один раз упал: `uv trampoline failed to canonicalize script path` → использован интерпретатор venv.
- `mypy`: **не установлен** → typecheck **BLOCKED** в этом окружении.
- Skipped test (подтверждено через `pytest -rs`): `tests/test_artifact_factory.py:139` — `SKIPPED LibreOffice not installed`.

### Web (`apps/web`)

| # | Command | Exit | Result |
|---|---------|------|--------|
| 5 | `npm run lint` | **0** | Warnings: `chat/page.tsx` и `tasks/page.tsx` exhaustive-deps; `layout.tsx` no-page-custom-font |
| 6 | `npx tsc --noEmit` | **0** | Clean |

### VS Code extension (`apps/vscode-extension`)

| # | Command | Exit | Result |
|---|---------|------|--------|
| 7 | `npx tsc --noEmit` | **0** | Clean |
| 8 | `npm test` (`compile` + `node --test out/test/*.test.js`) | **0** | **19 passed**, 0 failed |

---

## 2. Покрытие по execution path (наличие, не полнота)

| Path | Primary tests | Gap |
|------|---------------|-----|
| Chat + tools | `test_chat_*`, `test_tool_parse_and_approvals`, `test_orchestrator_limits` | Нет live multi-provider LLM |
| MCP chat loop | `test_mcp_chat_loop` (memory fixture + mock LLM) | Нет реального STDIO/HTTP MCP E2E в CI здесь |
| MCP SSRF | `test_mcp_ssrf_blocked` (unit URL validator) | Нет redirect/DNS-rebind integration |
| Grants | allow/deny в `test_mcp_chat_loop` | Нет project_id; нет теста revoke API |
| Tenancy | `test_tenancy_leak`, `test_tenancy_operator`, `test_health_and_auth` | RLS GUC на worker не тестирован; SQLite ≠ Postgres RLS |
| Skills | `test_skills_platform`, `test_skills_permissions` | Selection evals только; **нет** HTTP integration для `/api/v1/skills*` |
| Artifacts | `test_artifact_factory` | Visual/LO опционально; нет adversarial OOXML fuzz |
| Tasks | `test_claim_recovery`, `test_task_recovery`, `test_durable_state`, `test_task_handlers`, `test_product_surface` | Нет multi-worker Redis chaos в этом прогоне |
| Policy | `test_policy_engine`, `test_sandbox_policy`, `test_ssh_security` | — |
| IDE webview | extension `test/markdown.test.ts`, host-actions | Next.js web Markdown/CSP не тестирован |
| Deploy/backup | скрипты есть | **Не выполнялись** в этом аудите |

---

## 3. Предлагаемые новые тест-кейсы (конкретно)

### AuthZ / grants (Prompt 02)

1. `test_mcp_grant_project_scope_enforced` — grant с `project_id=A` должен deny invoke, когда chat/project — B.
2. `test_mcp_grant_revoke_removes_catalog_and_invoke` — после revoke каталог пуст + invoke 403.
3. `test_mcp_grant_deny_overrides_allow_across_rows` — несколько строк grant; любой deny побеждает.
3b. `test_mcp_null_scope_grant_is_hub_wide_or_rejected` — задокументировать intended policy; assert.
3c. `test_mcp_execute_risk_requires_approval_in_chat` — ToolSpec.requires_approval enforced до invoke.

### Network (Prompt 03)

4. `test_mcp_http_no_redirect_follow` — mock 302 на private IP → blocked / error (не fetched).
5. `test_mcp_http_dns_rebinding` — resolve public затем connect на private (или mock) → fail closed.
6. `test_mcp_sse_redirect_policy` — задокументировать и assert поведение SSE client.

### STDIO (Prompt 04)

7. `test_stdio_command_not_allowlisted` — ожидать `stdio_command_denied`.
8. `test_stdio_process_terminates_after_discover` — нет orphan PID после exit context.
9. `test_stdio_env_does_not_inherit_process_secrets` — parent `AWS_*` / `JWT_*` отсутствуют, если не explicit.

### Reliability (Prompt 05)

10. `test_chat_mcp_catalog_failure_is_audited_not_silent` — inject discover exception → structured log/metric, не bare pass.
11. `test_mcp_invoke_timeout_surfaces_typed_error` — короткий timeout → код `McpRuntimeError`, не пустой ok.

### Artifacts (Prompt 06)

12. `test_artifact_repair_loop_bounded` — factory/orchestrator останавливается после N неудачных QA attempts.
13. `test_qa_failed_blocks_attach_when_policy_strict` — опциональный fail-closed mode.
14. Marker job: `pytest -m libreoffice` в CI с образом soffice.

### Skills (Prompt 07)

15. `test_skill_execution_eval_tool_trace` — fixture ожидает sequence tools / policy denials, не только selection IDs.
16. Negative: imported skill с заявленными elevated tools всё равно denied policy.

### Jobs (Prompt 08)

17. `test_recover_stale_tasks_respects_hub_id` — multi-hub DB fixture.
18. `test_worker_sets_rls_guc_before_query` — только Postgres.
19. `test_cancel_during_running_lease` — cancel + claim interaction.
19b. `test_recover_stale_requeues_arq_job` — после lease expiry + cron job claimable без manual resume.
19c. `test_vscode_local_run_respects_hub_approval_policy` — контракт после wiring (R-19).

### Web / IDE

20. Web: CSP header или meta на chat page; XSS fixtures для assistant Markdown.
21. Extension: large payload (>N MB) chat attach handling (частично через server flag `too_large` — assert UI).

---

## 4. Тесты не выполнялись (и почему)

| Item | Почему |
|------|--------|
| `alembic upgrade` на Postgres | Destructive / side effects окружения; вне scope baseline |
| Docker compose stack E2E | Внешние сервисы; не требуется для doc baseline |
| Live MCP HTTP/STDIO servers | Network + side effects процесса |
| `pytest -m libreoffice` с soffice | Бинарник может отсутствовать; опционально |
| Web `next build` | Тяжелее; lint+tsc достаточно для сигнала baseline |
| Provider live calls | Cost / secrets / non-determinism |

---

## 5. Остаточный риск тестов

Прохождение suite на SQLite+mock **не** доказывает Postgres RLS, Redis failover под нагрузкой или production MCP sandboxing. Зелёные unit/integration — **необходимы, но недостаточны** для release.