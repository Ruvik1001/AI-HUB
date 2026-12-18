# PROGRESS — Prompt 04 (MCP production platform)

| Field | Value |
|-------|--------|
| Date (UTC) | 2026-12-18 |
| Prompt | `tmp/prompts/04_HUB_MCP_PRODUCTION.md` |
| Status | **DONE_WITH_LIMITATIONS** |
| MCP GA claim | **NO** (`ga_claim: false`) |
| Live container sandbox E2E | **NOT RUN** |
| Push | not performed (Rule 10) |
| Baseline HEAD | `e2229db` (dirty working tree; Prompt 00–04 uncommitted) |

## Scope

Production-grade MCP contour: SDK pin + upgrade policy, STDIO + Streamable HTTP, session lifecycle with reuse, authz recheck, SSRF/HTTP hardening (existing + tests), sandbox fail-closed, reliability/diagnostics, reference servers + tests, honest capabilities/UI — without declaring GA.

## Findings confirmed / dismissed

| Item | Result |
|------|--------|
| Official SDK pin 2.3.0 | Confirmed |
| Grant recheck before side effect | Confirmed |
| SSRF / pin-IP / redirect policy | Confirmed |
| Production sandbox fail-closed | Confirmed (unit) |
| Process-per-call / no session pool | **Closed** — owner-task session pool |
| SSE as primary remote path | Retained as **legacy compat only** (no pool) |
| Live Docker/Podman MCP E2E on this host | **NOT RUN** — G-08 remains Partial |
| Resources/prompts product invoke | Not added (no authz product need) |

## Implemented

- `runtime/session_pool.py` — reusable sessions via dedicated owner asyncio Task (anyio-safe)
- `sdk_runtime.py` — pool integration; SSE one-shot; safer `max_bytes`; reconnect on transport failure
- `manager.py` — `_pool_key`; invalidate pool on delete/disable/config change
- `capabilities.py` + `GET /api/v1/mcp/capabilities` + product `mcp` report
- MCP UI shows SDK pin, transport features, beta/not GA
- `reference_servers.py` — STDIO module + Streamable HTTP ASGI app
- Tests: `test_mcp_session_pool.py`, `test_mcp_streamable_http.py`
- Restored `can_enable_operator_mode` (Prompt 02 regression blocking API tests)
- Test env: dedicated default; shared tests set `AIHUB_ALLOW_SHARED_MULTI_TENANT=1`
- Docs: MCP_OPERATIONS, MCP_SECURITY (+ru), features, CURRENT_STATE, GAP G-08, readiness matrix

## Tests

| Command | Result |
|---------|--------|
| `pytest -k "mcp or outbound_policy or tenancy_operator"` | **94 passed**, 1 skipped, 251 deselected |
| Live Docker STDIO sandbox E2E | **NOT RUN** |
| Staging MCP GA gate | **NOT RUN** |

## Security impact

- Side-effect authz still re-checked; stale tool cache not trusted for auth.
- HTTP SSRF controls unchanged; DNS/metadata/IPv6 cases covered in tests.
- Session reuse reduces leaked STDIO processes when pool invalidate/cleanup works; live container proof still missing.
- Capabilities/UI cannot claim MCP GA.

## Migration / rollout

- No DB migration.
- Operators: keep `AIHUB_EXECUTION_PROFILE=production` for STDIO; provide Docker/Podman; pin images.
- Optional config: `session_reuse`, `session_idle_seconds`, `session_ping` (legacy only).
- Existing installs: restart API/worker to load session pool; no schema change.

## Known limitations

- MCP remains **beta**; OAuth remote lifecycle UI incomplete.
- Container sandbox E2E / dind CI proof **NOT RUN** → G-08 Partial.
- Modern MCP removed `ping`; health is invoke/discover failure + mark_broken.
- Resources/prompts listed on discover only — no invoke API.

## Next prompt readiness

Prompt **05** (or series remaining) can proceed. MCP GA still blocked on staging/CI sandbox + reference E2E PASS.
