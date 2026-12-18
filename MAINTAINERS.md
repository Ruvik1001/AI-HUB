# Maintainers and ownership

This map is for **open-source triage**, not a commercial SLA.

| Area | Path / surface | Owner label | Notes |
|------|----------------|-------------|-------|
| Core / tenancy / auth | `packages/core`, `apps/api` auth | `@platform-core` | Fail-closed RLS; see ADR-001 |
| LLM / budgets | `packages/llm` | `@platform-llm` | No invented quality claims |
| Tasks / workers | `packages/tasks`, `apps/worker` | `@platform-jobs` | Durable jobs; live broker drills optional |
| MCP | `packages/mcp_manager` | `@platform-mcp` | Beta until live container E2E |
| Artifacts | `packages/artifact_factory` | `@platform-artifacts` | Visual QA needs LibreOffice |
| Web UI | `apps/web` | `@platform-web` | Capabilities-driven badges |
| VS Code extension (in-tree) | `apps/vscode-extension` | `@platform-ide` | Prefer AI-HUB-IDE for product IDE |
| Deploy / ops | `deploy/`, `docs/operations/` | `@platform-ops` | Backup/restore drills |
| Docs / community | `docs/`, `CONTRIBUTING*` | `@docs` | EN/RU pairs |
| Security reports | [SECURITY.md](SECURITY.md) | `@security` | Advisories only — no public exploits |
| Releases / supply chain | `docs/releases/`, `.github/workflows/release.yml` | `@release` | Cosign UNVERIFIED until OIDC PASS |

## Hub ↔ IDE

| Product | Repository | Compatibility SoT |
|---------|------------|-------------------|
| Platform | this repo | `docs/contracts/HUB_IDE_CONTRACT.json` |
| IDE overlay | [AI-HUB-IDE](https://github.com/Ruvik1001/AI-HUB-IDE) | same contract file (mirrored) |

## Adding maintainers

1. Open a Discussion or Issue describing ownership area.
2. Update this file in the same PR that grants triage rights.
3. Do **not** imply paid support or response SLAs.

Russian: [MAINTAINERS.ru.md](MAINTAINERS.ru.md).
