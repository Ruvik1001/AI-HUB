# PROGRESS — Prompt 16 (Platform release engineering / supply chain)

| Field | Value |
|-------|--------|
| Date (UTC) | 2026-12-18 |
| Prompt | user PROMPT 16 |
| Status | **DONE_WITH_LIMITATIONS** |
| Tag publish / GHCR promote | **NOT RUN** |
| Cosign / attestations | **UNVERIFIED** (OIDC publish not exercised) |
| Push | not performed (Rule 10) |
| Baseline HEAD | `e2229db` (dirty; prompts 00–16 uncommitted) |

## Scope

Reproducible SemVer + locked deps + CI/release gates (lint/type/unit/integration/security/migrations/compose), SBOM/checksums, license policy, expand/contract migration honesty, OSS notices/security docs — without claiming signed GA.

## Findings

| Item | Result |
|------|--------|
| Product `VERSION` `0.2.0-pilot` vs PEP 440 | **Fixed** — packaging uses `0.2.0a0`; map in `pep440_map.py` / `check_version.py` |
| `uv export` / notices | Generated `THIRD_PARTY_NOTICES.md` after PEP 440 fix |
| Cosign | Workflow documents **UNVERIFIED**; never claim signed |
| Live tag release rebuild | **NOT RUN** in this environment |
| G-20 | **Partial** — pipeline shipped; publish/Cosign evidence open |

## Implemented

- Root `VERSION` + `ai_hub_core.version.product_version()`; channels doc
- Scripts: `check_version`, `pep440_map`, `gen_third_party_notices`, `gen_release_notes`, `check_license_policy`
- Docs: `SUPPLY_CHAIN(.ru)`, `CHANNELS`, `RELEASE_REPORT_TEMPLATE`, compat/migration/checklist/release updates
- CI: version + bandit HIGH + license; SBOM artifact; `gates` aggregate; rewritten `release.yml` (Trivy CRITICAL, SBOM block publish, release-gate)
- OSS: `LICENSE`, `SECURITY.md`, `CONTRIBUTING`, generated notices (no marketplace content)
- Unit: `tests/test_version_authority.py`

## Tests

| Command | Result |
|---------|--------|
| `python scripts/check_version.py` | **OK** (`product=0.2.0-pilot pep440=0.2.0a0`) |
| `python scripts/check_license_policy.py` | **OK** |
| `python scripts/gen_third_party_notices.py` | **wrote** notices |
| `pytest tests/test_version_authority.py` | **3 passed** |
| Bandit `--severity-level high` | **OK** (exit 0; CI flag fixed from invalid `-llll`) |
| Tagged release rebuild from CI metadata | **NOT RUN** |
| Cosign keyless | **UNVERIFIED** |

## Known limitations

- Cosign / GitHub attestations require OIDC + registry push — not PASS here
- Full Trivy image CRITICAL + Syft on built images only in `release.yml` (tag/dispatch)
- Down-migrations **not** claimed safe; N=1 upgrade path only
- Stable channel / GA signing policy **not** claimed

## Acceptance residual

A tagged release **can** be rebuilt when CI artifacts (digests, SBOM, metadata checksums, release report) are filled from a green `release.yml` run — that promote path remains **NOT RUN** on this host. Fill `RELEASE_REPORT_TEMPLATE.md` from workflow artifacts before any public claim.
