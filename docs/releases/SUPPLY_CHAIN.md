# Software supply chain (Platform)

## Authoritative version

| Source | Role |
|--------|------|
| Root `VERSION` | **Single authority** for product SemVer / pre-release label |
| `pyproject.toml` `[project].version` | PEP 440 map of `VERSION` (`scripts/pep440_map.py` / `check_version.py`) |
| `GET /api/v1/product/capabilities` → `version` | Reads `ai_hub_core.version.product_version()` |
| Git tag | `v` + `VERSION` (e.g. `v0.2.0-pilot`) |

### Channels

| Channel | Tag / label | Meaning |
|---------|-------------|---------|
| `pilot` | `*-pilot` | Self-hosted beta; not GA |
| `rc` | `*-rc.N` | Release candidate; digests frozen for staging |
| `stable` | `X.Y.Z` | Only after GA decision + signed promote (not claimed yet) |
| `dev` | `main` | Unreleased |

## Reproducible builds

- Python: `uv.lock` committed; `uv sync` in CI
- Images: `deploy/docker/Dockerfile.runtime` multi-target; promote by **digest** not `:latest`
- Metadata: `deploy/scripts/release_metadata.sh` → JSON + `.sha256`
- SBOM: CycloneDX (python env + image via Syft in release workflow)

## CI gates (P0 vs report)

| Gate | CI job | Publish rule |
|------|--------|--------------|
| Ruff + architecture + version | `python` | Must pass |
| Unit / PG RLS / integration subset | `python` | Must pass |
| Alembic upgrade | `python` | Must pass |
| Gitleaks | `python` | Must pass |
| pip-audit | `python` | Must pass (fix critical) |
| License policy | `python` | Must pass deny-list |
| Bandit SAST | `python` | Report + fail on HIGH when configured |
| Compose config + restore drill | `compose` | Must pass |
| Web lint/build | `web` | Must pass |
| Extension typecheck/tests | `vscode-extension` | Must pass |
| Trivy image CRITICAL | `release.yml` | Must pass before promote |
| Cosign / attestations | `release.yml` | **Optional** — `UNVERIFIED` if keys/OIDC missing; never claim signed |
| SBOM | CI + release | Artifact required; tool failure → `UNVERIFIED` JSON, block **publish** |

**No publication** if P0 jobs fail or are skipped (`if: always()` soft jobs do not count as green for release).

## Secrets / keys

- Cosign / attestation private material: CI OIDC or KMS only — **never** in git
- `secrets.env` gitignored; examples are fictional

## OSS docs

- `LICENSE` (MIT)
- `THIRD_PARTY_NOTICES.md` (`scripts/gen_third_party_notices.py`)
- `SECURITY.md` vulnerability disclosure
- `CONTRIBUTING.md` (+ `.ru.md`)
- No proprietary Marketplace content in release artifacts
