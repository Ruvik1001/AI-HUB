# MCP authorization model

**ADR:** [ADR-007](../engineering/ADR/007-mcp-grant-scopes.md)  
**Code:** `packages/mcp_manager/authz.py`, `manager.py` · API `apps/api/.../routers/mcp.py`

## Scope inheritance table

| Grant fields | Scope name | Matches when |
|--------------|------------|--------------|
| `hub_id` (always) | Tenant | Manager/session hub equals grant hub (hard boundary) |
| `project_id IS NULL` | Tenant-wide | Any project context (including none) |
| `project_id = P` | Project-scoped | `ctx.project_id == P` only; **missing ctx.project_id → deny** (no escalation) |
| `user_id = U` | User-scoped | `ctx.user_id == U` |
| `role = R` | Role / service | `ctx.role == R` exact (`service` for service identity) |
| `user_id` + `role` | Combined | **AND** both match |
| `revoked_at` set | — | Never |
| `expires_at <= now` | — | Never |

**Non-inheritance:** Project grant ≠ tenant-wide. Tenant A grant ≠ tenant B. Role `member` ≠ `owner`. User A ≠ user B.

**New grants** must set `role` and/or `user_id` (`mcp_grant_invalid_subject` otherwise).

## Decision flow

```mermaid
flowchart TD
  req[Invoke or catalog filter] --> ctx[Build McpAuthzContext from AuthContext]
  ctx --> hub{hub_id match + server in hub?}
  hub -->|no| deny1[deny server_not_found / hub_mismatch]
  hub -->|yes| en{server enabled?}
  en -->|no| deny2[deny server_disabled]
  en -->|yes| grants[Load mcp_grants for hub+server]
  grants --> match[Filter: active subject project tool allow/deny]
  match -->|none| deny3[deny grant_missing / mismatch / expired / revoked]
  match -->|deny list hit| deny4[deny tool_denied]
  match -->|allow| elev{Elevated risk?}
  elev -->|yes and not approved| deny5[deny approval_required]
  elev -->|ok| recheck[Re-authorize immediately before side effect]
  recheck -->|fail| deny6[deny pre_side_effect]
  recheck -->|ok| strip[strip_scope_spoof_keys on arguments]
  strip --> call[call_tool_async / return ToolSpec]
```

## Call sites

| Action | Entry |
|--------|--------|
| Create grant | `POST /api/v1/mcp/grants` → `McpManager.set_grant` |
| List grants | `GET /api/v1/mcp/grants` |
| Revoke | `DELETE /api/v1/mcp/grants/{id}` → soft `revoked_at` |
| Catalog / chat discovery filter | `tool_specs_for_user(ctx)` → `authorize_tool` |
| Execute | `invoke` / `invoke_namespaced` → authorize → approval → **re-authorize** → strip args → SDK call |
| Chat | `services/chat.py` builds ctx from `AuthContext` + `conv.project_id` |

## Reason codes (audit / diagnostics)

| Code | Meaning |
|------|---------|
| `mcp_granted` | Allow |
| `mcp_grant_missing` | No matching allow |
| `mcp_grant_expired` | `expires_at` passed |
| `mcp_grant_revoked` | Soft-revoked |
| `mcp_project_mismatch` / `mcp_project_context_required` | Project scope |
| `mcp_user_mismatch` / `mcp_role_mismatch` | Subject |
| `mcp_tool_denied` | Deny list |
| `mcp_viewer_denied` | Viewer cannot invoke MCP |
| `mcp_approval_required` | Elevated risk without approval |
| `mcp_server_not_found` / `mcp_server_disabled` | Server |
| `mcp_grant_invalid_subject` | Create validation |

Public HTTP deny body: `{ "error": "not_authorized", "reason_code", "decision_id" }` — no secrets, no cross-tenant resource existence hints.

## Race: revoke vs in-flight invoke

Authorization is **not** frozen at discovery. Decision is made at invoke entry and **again immediately before** `call_tool_async`. A grant revoked after catalog load / after first check but before side effect fails closed on the second check.

Long-running MCP calls already past the second check are not preempted mid-transport (see Prompt 05 for cancellation); new calls are denied.

## Migration

Alembic `0006_mcp_grant_lifecycle`: additive `expires_at`, `revoked_at`, `created_at` (Postgres). No privilege expansion. See migration docstring for expand/contract / rollback notes.
