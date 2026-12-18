# Release checklist

## Pre-cut

- [ ] `VERSION` bumped; `scripts/check_version.py` green
- [ ] `CHANGELOG.md` updated; `scripts/gen_release_notes.py` reviewed
- [ ] Compatibility matrix row + N=1 upgrade path reviewed
- [ ] CI **gates** job green (python, compose, web, vscode-extension) — no skipped P0
- [ ] Architecture / gitleaks / pip-audit / license policy / bandit CRITICAL green
- [ ] Container build (api/worker/migrate) + Trivy CRITICAL + SBOM attached (not UNVERIFIED if publishing)
- [ ] Staging deploy of **candidate digests**
- [ ] Staging smoke: `/livez`, `/readyz`, login, one chat, one job
- [ ] Backup taken on staging and prod before promote
- [ ] Restore drill run in CI or staging (`deploy/scripts/restore_drill.sh`)
- [ ] Fill [RELEASE_REPORT_TEMPLATE.md](../releases/RELEASE_REPORT_TEMPLATE.md)

## Promote

- [ ] Record digests in release metadata JSON + checksums
- [ ] Prod migrate job once (advisory lock); `AIHUB_AUTO_MIGRATE=0`
- [ ] Prod roll containers to **same** digests
- [ ] Health gate 15m
- [ ] Tag git `v` + `VERSION` when cutting; stable only after GA + signing policy

## Honesty — gates not fully verified in this environment

Document in release notes if any of these were skipped:

| Gate | Status in default CI |
|------|----------------------|
| Full multi-node scale soak | **Not in CI** — manual / staging |
| Cosign keyless signature | **Optional** — workflow may skip without OIDC registry push |
| Clean install from GHCR pull (no local build) | **Release workflow** when registry credentials present |
| LibreOffice artifact visual QA in prod image | Built in `artifact` target; full QA needs staging data |

## Post-release

- [ ] Checksums for backup artifacts stored offline
- [ ] Open follow-ups for any skipped gates
