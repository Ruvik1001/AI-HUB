# Execution paths (verified symbols)

**Audit date:** 2026-12-18 · HEAD `597af17`  
**Rule:** only paths with an executable symbol chain. Docs without code links = unverified.

---

## 1. Chat request → model → tool call → result

```
Channel (web/Telegram/VS Code)
  → POST /api/v1/chat
  → apps/api/.../routers/chat.py::chat
  → apps/api/.../services/chat.py::chat
       ├─ AuthContext (deps.get_current_user) + budget/lock
       ├─ ConversationService / MemoryService / skills bind
       ├─ ModelRouter (packages/llm/.../router.py) tool loop
       │     max_tool_rounds, request_timeout, abort_check
       ├─ _tool_exec (chat.py) per tool name
       │     ├─ mcp.* → policy_engine.evaluate → McpManager.invoke_namespaced
       │     └─ else → agents ssh_tool.execute_tool_call / native tools
       └─ persist reply + usage + optional Task (Multitask)
```

| Stage | Symbol | Notes |
|-------|--------|-------|
| HTTP | `routers/chat.py::chat` | Entry |
| Orchestration | `services/chat.py::chat` | Full turn |
| Policy | `ai_hub_agents.policy_engine.evaluate` | Default DENY; MCP needs grants |
| LLM | `ai_hub_llm.router.ModelRouter` | OpenAI-compatible; `LLM_MOCK` in tests |
| Abort | `HUB_CONTROL.is_aborted` + `RequestAborted` | Operator abort path |
| Tests | `tests/test_chat_*.py`, `test_mcp_chat_loop.py`, `test_tool_parse_and_approvals.py` | |

**Threat/failure notes:**
- MCP catalog load wrapped in bare `except Exception` (`chat.py` ~760–777) → MCP tools silently omitted.
- Tool result attachment size cap ~12MB hex in chat outbound.
- `ToolSpec.requires_approval` is set for elevated MCP risk in `tool_specs_for_user`, but **`chat._tool_exec` does not enforce an approval gate for `mcp.*`** (only policy allow + grant re-check) — see R-15.
- Ask mode still filters MCP catalog to `RiskClass.READ` before offering tools.

---

## 2. MCP discovery → tool spec → policy → transport → result

```
POST /api/v1/mcp/servers/{id}/discover  (owner/admin)
  → McpManager.discover
  → sdk_runtime.discover_async → _with_client
       memory | streamable_http | sse | stdio
  → cache tools in server.config["_discovered_tools"]

Chat / GET /api/v1/mcp/catalog
  → McpManager.tool_specs_for_user
  → filter via tool_allowed (grants)
  → ToolSpec → OpenAI tools / public catalog

Invoke (chat or POST /api/v1/mcp/invoke)
  → tool_allowed → call_tool_async → typed McpRuntimeError on failure
```

| Piece | Path |
|-------|------|
| Router | `apps/api/.../routers/mcp.py` |
| Manager | `packages/mcp_manager/.../manager.py` |
| SDK runtime | `packages/mcp_manager/.../sdk_runtime.py` |
| HTTP SSRF gate | `network_policy.validate_mcp_http_url` (`follow_redirects=False` on httpx client) |
| STDIO allowlist | `stdio_policy.resolve_command` |
| Tests | `tests/test_mcp_chat_loop.py`, `tests/test_mcp_and_memory.py` |

---

## 3. Grant create / revoke → enforcement

**Create**

```
POST /api/v1/mcp/grants  (owner/admin)
  → McpGrantIn {server_id, role, user_id, tool_allow, tool_deny}
  → McpManager.set_grant  (optional project_id param exists on manager ONLY)
```

**Enforcement**

```
McpManager.tool_allowed / _grant_matches(role, user_id)
  → deny list overrides allow; empty matching grants → False
  → if grant.role and grant.user_id both null → matches ALL callers (hub-wide)
policy_engine: tool startswith "mcp." requires granted_tools list
chat._tool_exec: evaluate then invoke_namespaced (re-check)
  → does NOT consult ToolSpec.requires_approval
```

**Create semantics:** `set_grant` always **INSERT** (no upsert) → grant rows accumulate (R-16).

**Revoke**

| Mechanism | Present? | Evidence |
|-----------|----------|----------|
| `DELETE /api/v1/mcp/grants/{id}` | **No** | `routers/mcp.py` has POST grants only |
| Delete server cascades grants | **Yes** | `McpManager.delete_server` |
| `project_id` on model | **Yes** | `models.McpGrant.project_id` (Alembic 0003) |
| `project_id` in API schema | **No** | `McpGrantIn` lacks field |
| `project_id` in `_grant_matches` | **No** | Only role/user_id |

Tests: grant deny/allow in `test_mcp_chat_loop.py` (hub-scoped, not project-scoped).

---

## 4. STDIO process start / stop

```
transport == "stdio"
  → config.enabled_runtime must be true (else honest stub)
  → resolve_command (basename allowlist: uv/uvx/npx/npm/node/python…)
  → StdioServerParameters(command, args, env)
  → async with Client(params) as client: …  (SDK-managed lifecycle)
```

| Concern | Code |
|---------|------|
| Allowlist | `stdio_policy.py` |
| Env | Explicit `config.env` map passed through; `_looks_secret_key` filter is a **no-op** (`or True` then full map) — R-17 |
| Stop/cleanup | Relies on MCP SDK `Client` context manager — **ephemeral per discover/invoke**; no process pool / Hub cgroup |
| Tests | Registration paths; runtime spawn **not** heavily integration-tested here |

---

## 5. HTTP MCP request / redirect / DNS

```
validate_mcp_http_url(url)
  → scheme http/https; block metadata hosts; forbid token query keys
  → socket.getaddrinfo → reject private/loopback/link-local/… unless AIHUB_MCP_ALLOW_PRIVATE
streamable_http:
  → httpx.AsyncClient(follow_redirects=False) + streamable_http_client
sse:
  → Client(sse_client(url))  — custom redirect policy not Hub-wrapped
```

| Control | Status |
|---------|--------|
| Private IP block at resolve time | Implemented + unit `test_mcp_ssrf_blocked` |
| Redirect follow disabled (streamable HTTP) | Implemented |
| Pin resolved IP to connect (anti-rebind) | **Not found** |
| Re-validate after redirect | N/A if no redirects; SSE unverified |

---

## 6. Skill discover / select / load / execute / evaluate

```
SkillCatalog (packages/skills)
  → discover packages from skills_catalog + imported
  → select_skills (keywords → intents → risk/budget filters)
  → progressive.bind / prompt_block into system prompt
  → tools skills_list / skills_apply (advisory; cannot expand authz — trust.py)
eval_runner.run_skill_evals
  → compares select_skills IDs to expect_include/exclude fixtures
```

**There is no separate skill bytecode/runtime executor.** “Execute” = model follows prompt text + normal tools under policy.

Tests: `tests/test_skills_platform.py`, `tests/test_skills_permissions.py`.

---

## 7. Artifact request → typed model → render → PDF → QA → repair

```
doc_create (agents/doc_tool.py)
  → ArtifactFactory.create (unless AIHUB_ARTIFACT_LEGACY)
  → Pydantic DeckDocument / WordDocument
  → render_pptx / render_docx / …
  → run_qa (model structural + OOXML zip checks)
  → optional try_libreoffice_pdf if AIHUB_ARTIFACT_LIBREOFFICE / flag
  → deliver() → hub file_ids + qa companions
chat deck path:
  → first pptx marked draft; prompts model to re-call with repair_hints
  → evaluate_delivery_gate (call counts — interim)
```

| Claim | Reality |
|-------|---------|
| `ArtifactFactory.max_retries` | Constructor field; **not used** in `create()` |
| Visual QA | Only if LibreOffice produces PDF notes — not pixel/layout inspector |
| Bounded repair loop in code | Factory: hints only (`max_retries` unused). Chat: draft nudge + **one** delivery-gate re-chat (`max_tool_rounds` 12/4) — not an unbounded/internal re-render loop |
| Tests | `tests/test_artifact_factory.py` (+ optional `@pytest.mark.libreoffice`) |

---

## 8. Task enqueue → claim → running → retries → cancel → recovery

```
TaskService.create / queue / enqueue_task_job (ARQ run_task)
  → worker run_task(task_id, hub_id, user_id)
  → TaskService.claim (FOR UPDATE; lease; attempts ≤ MAX)
  → execute_claimed → run_handler
  → COMPLETED | RETRY | FAILED
cancel: POST /api/v1/tasks/{id}/cancel → set_status(CANCELLED)
recovery: recover_stale_tasks cron → RUNNING with expired lease → RETRY
         claim also recovers expired RUNNING lease
```

| Piece | Path |
|-------|------|
| Service | `packages/tasks/.../service.py` |
| Worker | `apps/worker/.../main.py` |
| API cancel | `routers/tasks.py::cancel_task` |
| Tests | `test_claim_recovery.py`, `test_task_recovery.py`, `test_durable_state.py`, `test_task_handlers.py`, `test_product_surface.py` |

**Gaps:**
- `recover_stale_tasks` selects RUNNING without hub filter (OK for single-hub DB; risky if shared multi-hub DB).
- Worker does not call `_set_hub_rls`.
- Recovery sets `RETRY` but **does not** call `enqueue_task_job` → stuck until `/resume` or `/run` (R-18).
- Cancel does not preempt an already-claimed in-flight ARQ worker.

---

## 9. IDE extension → backend auth/API → tool approval/status

```
apps/vscode-extension
  → aihub.login → api.loginWithPassword → POST /api/v1/auth/login
  → token storage → api() Authorization bearer
  → chatPanel → POST /api/v1/chat
  → bridge.ts poll POST /api/v1/devices/jobs/poll
  → localTools execute → POST .../jobs/{id}/result
  → devices/status, devices/deliver
Webview:
  → webviewHtml.ts CSP (default-src none; nonce script)
  → markdown.ts escapeHtml + XSS fixtures (test/markdown.test.ts)
```

Approvals: Hub `PendingApproval` + Telegram approve path exist in API tests; **VS Code extension is not wired to that lifecycle** — tool status = `tool_trace` + device job states; file diffs use client `editReview`; `local_run` has no Hub approve dialog (R-19).

---

## Cross-cutting entrypoints

| Process | Entry |
|---------|--------|
| API | `ai_hub_api.main` → `factory.create_app` |
| Worker | `arq ai_hub_worker.main.WorkerSettings` |
| Bot | `python -m ai_hub_bot.main` |
| Web | Next.js `apps/web` |
| Extension | `apps/vscode-extension/out/extension.js` |
| Local bridge | Typer CLI `aihub-bridge` |
