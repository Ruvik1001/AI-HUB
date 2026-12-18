# Maintainers и ownership

Карта для **open-source triage**, не коммерческий SLA.

| Область | Path / surface | Owner label | Notes |
|------|----------------|-------------|-------|
| Core / tenancy / auth | `packages/core`, `apps/api` auth | `@platform-core` | Fail-closed RLS; ADR-001 |
| LLM / budgets | `packages/llm` | `@platform-llm` | Без invented quality claims |
| Tasks / workers | `packages/tasks`, `apps/worker` | `@platform-jobs` | Durable jobs |
| MCP | `packages/mcp_manager` | `@platform-mcp` | Beta до live container E2E |
| Artifacts | `packages/artifact_factory` | `@platform-artifacts` | Visual QA нужен LibreOffice |
| Web UI | `apps/web` | `@platform-web` | Badges из capabilities |
| VS Code extension (in-tree) | `apps/vscode-extension` | `@platform-ide` | Продуктовый IDE — AI-HUB-IDE |
| Deploy / ops | `deploy/`, `docs/operations/` | `@platform-ops` | Backup/restore drills |
| Docs / community | `docs/`, `CONTRIBUTING*` | `@docs` | Пары EN/RU |
| Security | [SECURITY.md](SECURITY.md) | `@security` | Только Advisories |
| Releases / supply chain | `docs/releases/`, release workflow | `@release` | Cosign UNVERIFIED |

## Hub ↔ IDE

| Product | Repository | Compatibility SoT |
|---------|------------|-------------------|
| Platform | этот репозиторий | `docs/contracts/HUB_IDE_CONTRACT.json` |
| IDE overlay | [AI-HUB-IDE](https://github.com/Ruvik1001/AI-HUB-IDE) | то же зеркало |

English: [MAINTAINERS.md](MAINTAINERS.md).
