# PROGRESS — Prompt 04 (MCP production platform)

| Field | Value |
|-------|--------|
| Date (UTC) | 2026-12-18 |
| Prompt | `tmp/prompts/04_HUB_MCP_PRODUCTION.md` |
| Status | **DONE_WITH_LIMITATIONS** |
| MCP GA | **NO** (`ga_claim: false`) |
| Live container E2E | **NOT RUN** |
| Push | не выполнялся (Rule 10) |
| Baseline HEAD | `e2229db` (грязное дерево; 00–04 не закоммичены) |

## Scope

Production MCP: pin SDK, STDIO + Streamable HTTP, session reuse, authz recheck, HTTP/SSRF, sandbox fail-closed, reliability, reference servers + tests, честные capabilities — без GA.

## Implemented (кратко)

- Session pool (owner-task), invalidate на delete/disable/config
- Capabilities API/UI (`ga_claim: false`)
- Reference STDIO/HTTP servers + тесты
- Docs MCP_OPERATIONS / MCP_SECURITY
- Починен `can_enable_operator_mode` для API-тестов

## Tests

| Command | Result |
|---------|--------|
| `pytest -k "mcp or outbound_policy or tenancy_operator"` | **94 passed**, 1 skipped |
| Live Docker STDIO E2E | **NOT RUN** |

## Limitations

G-08 Partial до PASS контейнерного E2E в CI/staging. MCP не GA.

## Next

Следующий prompt серии. MCP GA — только после E2E evidence.
