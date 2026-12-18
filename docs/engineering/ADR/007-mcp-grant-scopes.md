# ADR-007: MCP grant scope semantics

- **Status:** Accepted (2026-12-18)
- **Context:** Prompt 02 / baseline R-01, R-02, R-15, R-16. `project_id` existed on `mcp_grants` but was ignored; null role+user matched every caller; no revoke/expiry; catalog filter and invoke used overlapping but incomplete checks.
- **Decision:**
  1. **Tenant** = `hub_id` from authenticated session / `McpManager(hub_id)` — never from tool arguments.
  2. **Canonical context** `McpAuthzContext(hub_id, user_id, role, project_id?)` is built only from AuthContext + verified memberships (conversation project or explicit verified project_id).
  3. **Subject:** new grants require `role` and/or `user_id` (AND when both set). Exact role match (no role inheritance). `role=service` allowed for service identities.
  4. **Project:** `project_id IS NULL` → tenant-wide. `project_id` set → exact match; missing project context → fail closed for that grant (does not escalate to tenant-wide).
  5. **Lifecycle:** soft-revoke via `revoked_at`; optional `expires_at`. Execution-time `authorize_tool` is source of truth; catalog uses the same function; invoke re-checks immediately before side effect.
  6. **Elevated MCP risk** (execute / external_send / production_change) requires `approved=True` or pending-approval gate in chat.
  7. Deny responses use sanitized `not_authorized` + `reason_code` + `decision_id` (no cross-tenant existence leaks).
- **Consequences:** Operators must pass `role` or `user_id` on grant create. Project-scoped tools need conversation/project context. Legacy null/null grants remain matchable until rewritten (no privilege expansion on migrate). STDIO sandbox deferred (Prompt 04).
- **Alternatives rejected:** Trusting model-supplied project_id; widening null/null to authenticated-all as a first-class API without explicit flag; skipping pre-side-effect re-check.
