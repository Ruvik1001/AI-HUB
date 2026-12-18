# Release checklist

## Pre-cut

- [ ] `CHANGELOG.md` updated; migration notes linked
- [ ] Compatibility matrix row reviewed
- [ ] CI on release commit green (lint, unit, integration, contract, gitleaks, pip-audit)
- [ ] Architecture check `scripts/check_architecture.py` green
- [ ] Container build (api/worker/migrate) + Trivy / SBOM attached to RC
- [ ] Staging deploy of **candidate digests**
- [ ] Staging smoke: `/livez`, `/readyz`, login, one chat, one job
- [ ] Backup taken on staging and prod before promote
- [ ] Restore drill run in CI or staging (`deploy/scripts/restore_drill.sh`)

## Promote

- [ ] Record digests in release metadata JSON
- [ ] Prod migrate job once
- [ ] Prod roll containers to **same** digests
- [ ] Health gate 15m
- [ ] Tag git `vX.Y.Z` when stable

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
