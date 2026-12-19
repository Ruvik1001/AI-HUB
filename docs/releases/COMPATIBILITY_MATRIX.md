# Compatibility matrix — RC 2026-12-18

Authoritative for this release candidate. Ops copy also at [operations/COMPATIBILITY_MATRIX.md](../operations/COMPATIBILITY_MATRIX.md) (keep in sync on promote).

**Single source of truth for Hub ↔ IDE pins:** [contracts/HUB_IDE_CONTRACT.json](../contracts/HUB_IDE_CONTRACT.json) (mirrored in AI-HUB-IDE). This matrix must match **tested** pins, not intention.

## Independent versions

| Component | Authority | Current | Notes |
|-----------|-----------|---------|-------|
| Backend / services | `VERSION` | `0.2.0-pilot` | Dedicated pilot, not production GA |
| AI-HUB IDE | `IDE_VERSION` | `0.1.0-preview` | Independent of Backend and of the Code-OSS pin |
| Extension `ai-hub.ai-hub` | `extensions/ai-hub/package.json` | `0.5.4` | Previous best-effort `0.5.3` |
| Local Runtime | `RUNTIME_VERSION` | `0.1.0` | Loopback runtime API `1.0.0` |
| Deployment bundle/config schema | `deploy/BUNDLE_SCHEMA` | `1` | Compose + scripts contract |
| Code-OSS host pin | `UPSTREAM` | `1.151.0` | Engine pin, **not** the IDE product version |
| Alembic head | `packages/core/alembic/versions` | `0010_job_envelope` | Checked by `scripts/check_release_matrix.py` |

## Platform stack

| Hub release | Min Postgres | Redis | Alembic | API auto-migrate | Upgrade from (N=1) | Notes |
|-------------|--------------|-------|---------|------------------|--------------------|-------|
| `0.2.0-pilot` / `main` RC | 16 (+ pgvector image if used) | 7.x | workspace / release-tagged head | **prod: off** (`AIHUB_AUTO_MIGRATE=0`) | prior `0.2.0-pilot` RC / same line | Single-hub or dedicated DB per hub |
| Older than N−1 | — | — | — | — | **not supported** | Restore backup + fresh migrate; no claimed in-place path |

Authoritative product version: root `VERSION` file (SemVer + channel suffix). Channels: [CHANNELS.md](CHANNELS.md).

## Process images

Staging and production **must** run identical digests per process (`api`, `worker`, `migrate`, `artifact`, `web`, `bot`). Tags are labels only.

## Client ↔ API

| Client | Version | API | Auth | Status |
|--------|---------|-----|------|--------|
| Web (same release) | with Platform image | `/api/v1` | session/JWT as shipped | beta |
| AI-HUB extension (IDE or vscode-extension tree) | `0.5.4` (prev best-effort `0.5.3`) | `/api/v1` | JWT SecretStorage | beta |
| Telegram bot | same release | internal bot secret + API | bot token | beta |
| External MCP clients | n/a | hub MCP grants | grant scopes | experimental/beta |

Incompatible server: extension shows actionable diagnostics (`livez`/`readyz`/capabilities + 401/403/429/5xx) — see AI-HUB-IDE `docs/api-matrix.md`.

## Expand / contract

| Change type | Policy |
|-------------|--------|
| Additive JSON fields on `/api/v1` | OK without bumping `apiMajor` |
| Remove / rename / type break | Deprecation warning ≥1 pilot/rc release; document in CHANGELOG; then remove |
| Breaking major | New `/api/v{N}`; refuse silent old clients |

## Hub ↔ IDE matrix pairs (tested behavior)

| Pair | Hub | Extension | Host | Evidence |
|------|-----|-----------|------|----------|
| current ↔ current | `0.2.0-pilot` | `0.5.4` | Code-OSS `1.151.0` | contract unit + package pins |
| current Hub ↔ previous IDE | `0.2.0-pilot` | `0.5.3` | `>=1.90.0` | matrix policy (best-effort) |
| new IDE ↔ oldest Hub | `0.2.0` | `0.5.4` | `1.151.0` | matrix policy if `/api/v1` |

Live E2E for all nine scenarios: see [E2E_HUB_IDE_21.md](E2E_HUB_IDE_21.md) — **mocked ≠ live**.

## IDE ↔ Code-OSS

| IDE overlay | Upstream tag | Upstream SHA | Node | Electron pin | Claimed artifacts |
|-------------|--------------|--------------|------|--------------|-------------------|
| post-Prompt-17 pin | `1.151.0` | `b0a88f1ae0e77a6c2f8c67a67ff4f514ab307a97` | 24.22.3 | 43.8.13 | overlay-package only; desktop installers **empty** (Prompt 18) |

IDE updates **independently** of Platform. Supported pair for this RC: Platform `0.2.0-pilot` + extension `0.5.4` + host `1.151.0`.

## Gallery / updates

| Surface | Source | Signing |
|---------|--------|---------|
| Extensions | Open VSX or bundled allowlist | Package integrity via host; Marketplace **forbidden** |
| IDE overlay channel | `preview` / `nightly` / `stable` | `stable` requires Ed25519 manifest key |

## Explicit incompatibilities

- Microsoft VS Code Marketplace clients/endpoints with AI-HUB IDE product.json
- Extension `0.5.x` against non-`/api/v1` hubs without compatibility shim
- Shared multi-hub Postgres without SF-01 remediation
