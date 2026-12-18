# Compatibility matrix — RC 2026-12-18

Authoritative for this release candidate. Ops copy also at [operations/COMPATIBILITY_MATRIX.md](../operations/COMPATIBILITY_MATRIX.md) (keep in sync on promote).

## Platform stack

| Hub release | Min Postgres | Redis | Alembic | API auto-migrate | Notes |
|-------------|--------------|-------|---------|------------------|-------|
| `0.2.0-pilot` / `main` RC | 16 (+ pgvector image if used) | 7.x | workspace / release-tagged head | **prod: off** (`AIHUB_AUTO_MIGRATE=0`) | Single-hub or dedicated DB per hub |

## Process images

Staging and production **must** run identical digests per process (`api`, `worker`, `migrate`, `artifact`, `web`, `bot`). Tags are labels only.

## Client ↔ API

| Client | Version | API | Auth | Status |
|--------|---------|-----|------|--------|
| Web (same release) | with Platform image | `/api/v1` | session/JWT as shipped | beta |
| AI-HUB extension (IDE or vscode-extension tree) | `0.5.x` | `/api/v1` | JWT SecretStorage | beta |
| Telegram bot | same release | internal bot secret + API | bot token | beta |
| External MCP clients | n/a | hub MCP grants | grant scopes | experimental/beta |

Incompatible server: extension shows actionable diagnostics (`livez`/`readyz`/capabilities) — see AI-HUB-IDE `docs/api-matrix.md`.

## IDE ↔ Code-OSS

| IDE overlay | Upstream tag | Upstream SHA | Node | Electron pin | Claimed artifacts |
|-------------|--------------|--------------|------|--------------|-------------------|
| `749ee58` + later | `1.107.1` | `994fd12f8d3a5aa16f17d42c041e5809167e845a` | 22.20.0 | 39.2.3 | linux-x64, windows-x64 **overlay-package** |

IDE updates **independently** of Platform. Supported pair for this RC: Platform `0.2.0-pilot` + extension `0.5.3`.

## Gallery / updates

| Surface | Source | Signing |
|---------|--------|---------|
| Extensions | Open VSX or bundled allowlist | Package integrity via host; Marketplace **forbidden** |
| IDE overlay channel | `preview` / `nightly` / `stable` | `stable` requires Ed25519 manifest key |

## Explicit incompatibilities

- Microsoft VS Code Marketplace clients/endpoints with AI-HUB IDE product.json
- Extension `0.5.x` against non-`/api/v1` hubs without compatibility shim
- Shared multi-hub Postgres without SF-01 remediation
