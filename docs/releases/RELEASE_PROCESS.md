# Release process

**English** | [Русский](RELEASE_PROCESS.ru.md)

This process publishes **preview** artifacts only after gates. It does not publish Stable, does not overwrite GitHub Releases, and does not move published tags.

## Independent versions

See [COMPATIBILITY_MATRIX.md](COMPATIBILITY_MATRIX.md) and [HUB_IDE_CONTRACT.json](../contracts/HUB_IDE_CONTRACT.json).

| Component | Current |
|-----------|---------|
| Backend | `0.3.1-pilot` |
| IDE | `0.2.2-preview` |
| Extension | `0.6.0` |
| Local Runtime | `0.1.0` |
| Deployment bundle schema | `1` |
| Code-OSS pin | `1.151.0` (host engine, not IDE version) |
| Alembic head | `0011_user_providers` |

## What is published

| Artifact | Registry / location | Notes |
|----------|---------------------|-------|
| `aihub-api`, `aihub-worker`, `aihub-migrate`, `aihub-mcp-gateway` | GHCR and GitHub Release image tarballs | Immutable tags `VERSION` and `sha-<commit>`; deploy by digest. Release also attaches `aihub-*-image.tar.gz` |
| Source archives | GitHub Release assets | `aihub-source.tar.gz` and `aihub-source.zip` of the tagged tree |
| SBOM, checksums, release manifest | GitHub Release assets | Re-downloaded and re-checked |
| Internal Python/uv packages | **not published** | Monorepo internals stay unpublished |
| VSIX / IDE overlay / desktop installers / IDE source | AI-HUB-IDE GitHub Release | Preview includes `aihub-ide-setup.exe`, `aihub-ide-setup.deb`, and `aihub-ide-source.*`; unsigned unless signing secrets exist |
| Desktop installers | Not claimed | `desktop_installers.claimed` is empty |

## Gates

1. Tag or explicit `workflow_dispatch` with `publish=true`. A normal `main` push does not publish.
2. Exact commit SHA, clean tree, version/matrix checks.
3. Required CI on that SHA is `success`.
4. Build real deployable images, scan CRITICAL, generate SBOM.
5. If publish is requested, push to GHCR, pull back by digest, re-scan.
6. Create a **new** GitHub prerelease. If the tag/release already exists, fail.
7. Download assets again and verify SHA-256.
8. Stable is refused: Hub is a dedicated pilot; signing credentials and installer smoke are absent.
9. Open VSX publish requires confirmed publisher authorization (currently absent).

## Credentials (metadata only)

Checked 2026-12-19: repository admin permission is present; Actions secrets count is `0`; environments count is `0`. No secret values were read. Cosign / Authenticode / Open VSX tokens are not configured.

## Channels

- `preview`: allowed after the gates above; unsigned unless a verified signature exists.
- `stable`: refused until signing, claimed installers, and smoke evidence exist.

Upgrade: [UPGRADE.md](UPGRADE.md). Rollback: [ROLLBACK.md](ROLLBACK.md). Limitations: [KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.md).
