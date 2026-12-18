# PROGRESS — Prompt 05 (Secure local execution / bridge / coding workspace)

| Field | Value |
|-------|--------|
| Date (UTC) | 2026-12-18 |
| Prompt | `tmp/prompts/05_HUB_LOCAL_EXECUTION.md` |
| Status | **DONE_WITH_LIMITATIONS** |
| Free-form host shell (production) | **Disabled** |
| Live VS Code UI E2E (modal/approval) | **NOT RUN** |
| Push | not performed (Rule 10) |
| Baseline HEAD | `e2229db` (dirty; prompts 00–05 uncommitted) |

## Scope

Close arbitrary command execution on developer workstations: typed ops, capabilities, workspace boundary, scrubbed env, timeouts/cancel/caps, agent staging, interactive terminal opt-in, bridge auth/protocol, tests + threat model docs.

## Findings

| Item | Result |
|------|--------|
| G-06 shell-string + full env | **Mitigated** in production path (typed ops + scrub) |
| Regex deny-list as boundary | **Removed** from security path |
| G-17 stub MCP banner | **Closed** — FS protocol; `shell:false` `mcp:false` |
| R-19 Hub PendingApproval in VS Code | **Partial** — client modal gates high-risk; Hub wiring still incomplete |
| Live electron approval E2E | **NOT RUN** |

## Implemented

### VS Code extension
- `opsCatalog.ts` — typed argv ops (git/test/build/pkg)
- `execTyped.ts` — spawn argv, scrubbed env, timeout, output cap, kill tree
- `envScrub.ts` — deny-by-default secrets
- `paths.ts` — UNC / symlink / drive / sensitive path blocks
- `worktree.ts` + edit Accept/Reject — Agent writes to `.aihub/staging/` first
- `approvals.ts` — modal for high-risk + interactive shell
- `localTools.ts` — `local_exec` / catalog; `local_run` freeform denied in production
- `bridge.ts` — protocol version + unknown tool reject
- Settings: `executionProfile`, `allowTrustedShell`

### local-bridge
- Versioned JSON protocol (`protocol.py`)
- HMAC short-lived tokens + replay nonce (`auth.py`)
- Hardened FS; `serve-stdio` no shell/MCP claim

### Hub
- `local_exec` / `local_ops_catalog` tool specs; matrix allowlists
- Capability `local_execution: beta`

### Docs
- `LOCAL_EXECUTION_THREAT_MODEL.md` (+ru), privacy updates, G-06/G-17, readiness matrix

## Tests

| Command | Result |
|---------|--------|
| `pytest tests/test_local_bridge_security.py` | **9 passed** |
| `npm test` in vscode-extension (incl. local-security) | **30 passed** |
| VS Code modal / Agent staging UI E2E | **NOT RUN** |

## Security impact

- Production profile: no arbitrary host shell from model tool calls.
- Residual: user can enable trusted shell in `dev` and click Allow; Hub PendingApproval not fully mirrored in extension.

## Migration

- Models should prefer `local_exec {op}` over `local_run {command}`.
- Operators: leave `aihub.executionProfile=production`.
- Agent mode: Accept pending edits to apply staging → workspace.

## Next

Prompt **06**. Optional: wire Hub PendingApproval into extension (close R-19).
