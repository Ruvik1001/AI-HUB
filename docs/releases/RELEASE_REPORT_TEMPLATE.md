# Release report — {{VERSION}}

| Field | Value |
|-------|--------|
| Date (UTC) | |
| Git tag | `v{{VERSION}}` |
| Commit SHA | |
| Workflow run URL | |
| Recommendation | `READY_FOR_LIMITED_BETA` / `HOLD` |

## Digests (immutable)

| Process | Image digest |
|---------|----------------|
| api | |
| worker | |
| migrate | |
| artifact | |
| web | |
| bot | |

Checksums: `release-metadata.json.sha256` attached to workflow artifacts.

## SBOM

| Artifact | Format | Status |
|----------|--------|--------|
| python env | CycloneDX | PASS / UNVERIFIED |
| api image | CycloneDX (Syft) | PASS / UNVERIFIED |

## Tests / gates

| Gate | Result |
|------|--------|
| CI `python` | |
| CI `compose` | |
| CI `web` | |
| CI `vscode-extension` | |
| Trivy CRITICAL | |
| Gitleaks | |
| pip-audit | |
| License policy | |
| Cosign / attestations | PASS / **UNVERIFIED** / SKIPPED |

Skipped required jobs ⇒ **do not publish**.

## Migrations

| Item | Notes |
|------|-------|
| Alembic head | |
| Expand/contract | Additive first; no claimed safe down-migration unless verified |
| Backup preflight | `backup.sh` before prod migrate |
| Migrate lock | advisory lock; one job |
| Supported upgrade path | from `N` previous: see compatibility matrix |

## Compatibility

Link: `docs/releases/COMPATIBILITY_MATRIX.md` row for this version.

## Known limitations

Link: `docs/releases/KNOWN_LIMITATIONS.md` + any gates **NOT RUN** this cut.

## Sign-off

| Role | Name | Date |
|------|------|------|
| Maintainer | | |
