# Target architecture (modular monolith)

**Audit date:** 2026-12-18  
**Constraint:** stay a modular monolith; no microservices / Kafka / K8s / Temporal unless a measured requirement forces them. Prefer interfaces inside packages.

---

## 1. Domain planes

| Plane | Responsibility | Current seed | Target contracts |
|-------|----------------|--------------|------------------|
| **Conversation & Orchestration** | Session, mode, continuum, plan/fast path, cancel, assemble | `services/chat.py`, `phase_plan.py` | Stable `Run` API; extract orchestration from HTTP |
| **Model Gateway** | Tiers, providers, tool calling, budget, telemetry | `packages/llm` | Provider-neutral adapters; capability matrix; optional LiteLLM *adapter* only if justified |
| **Tool Execution Plane** | Unified registry: native + MCP + local bridge + connectors | `ssh_tool.execute_tool_call`, `mcp_manager`, `local_jobs` | Namespaced tool IDs, JSON Schema I/O, risk class, approval, audit, server re-authz |
| **Skills Platform** | Curated playbooks, metadata, trust, eval | `packages/skills` | Manifest required; keyword filter + optional ranking; no remote exec |
| **Artifact Factory** | Typed content → render adapters → preview QA → store | `packages/artifact_factory` (+ thin `doc_create`) | LO thumbnail/PDF worker; drop legacy OOXML |
| **IDE Experience** | VS Code host, webview app, bridge, diffs | `vscode-extension`, `local-bridge` | Thin host; asset bundle; Markdown; capability-scoped local tools |
| **Project & Task Workflows** | Durable FSM, handlers, artifacts | `packages/tasks`, `projects` | Expand handlers; honest status; worker-owned heavy jobs |
| **Integration & Event Plane** | OAuth, webhooks, sync (future) | thin / absent | Idempotent events; not MCP-only |
| **Operations & Incidents** | Lockdown, abort, health, runbooks | `hub_control`, health | Stronger health probes; audit read |
| **Governance** | Tenancy, RBAC, secrets, retention, quotas | `core`, privacy, budgets | RLS fail-closed; real quotas later |

---

## 2. Unified tool contract (illustrative)

Every tool (native / MCP / bridge) should normalize to:

- `id` (namespaced), `description`, `input_schema`, `output_schema`
- `risk`: `read` | `write_reversible` | `execute` | `external_send` | `production_change`
- `permissions`, `requires_approval`, `execution_location`, `timeout_seconds`, `idempotent`
- Server **re-checks** grants on every invoke (never trust LLM tool list alone)

MCP becomes a **protocol adapter** feeding this registry — not a parallel chat path and not the only connector type.

---

## 3. MCP target (after baseline)

1. Pin official MCP Python SDK (read v2 migration notes before upgrade).
2. Session lifecycle: initialize → tools/list (pagination) → tools/call; reconnect/backoff/timeout.
3. Transports: STDIO + Streamable HTTP; SSE only if required.
4. Map discovered tools into Tool Execution Plane with hub/user/role/project grants.
5. Inject **allowed** MCP tools into ModelRouter `tools` for that turn.
6. Keep user workspace FS via VS Code bridge (`local_*`), not API-container MCP filesystem against user disks.

---

## 4. Artifact pipeline target

Brief → research → typed structure → design system → render adapter → preview (PDF/images in sandbox) → QA defects → revision → deliver PPTX/DOCX + optional PDF/notes.

Deck/doc **call-count gates** remain a temporary safety net, not the quality bar.

---

## 5. Tenancy target

- Application filters on `hub_id` **and** RLS fail-closed when `app.hub_id` unset.
- Worker sessions always set GUC.
- Docs use `hub_id` terminology (drop misleading `tenant_id` unless a real column appears).

---

## 6. Non-goals (near term)

- Rewriting into microservices
- Replacing ARQ with Temporal “because enterprise”
- Shipping hundreds of unreviewed third-party skills
- Claiming LiteLLM/pgvector until packages/migrations exist
