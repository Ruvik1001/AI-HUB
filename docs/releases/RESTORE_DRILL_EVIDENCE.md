# Restore drill evidence

| Field | Value |
|-------|--------|
| Date (UTC) | 2026-12-18 |
| Prompt | 03 — Backup / DR |
| Host | Windows audit workstation |
| Status | **NOT RUN** |
| Reason | Docker Client present (`desktop-linux`) but engine/Server not verified usable for compose up |
| CI harness | `.github/workflows/ci.yml` job `compose` → `deploy/scripts/restore_drill.sh` (disposable `aihub-restore-drill`) |
| Measured RTO | n/a (NOT RUN) |
| Measured RPO | n/a — batch backup interval only |
| Commands intended | `chmod +x deploy/scripts/*.sh && ./deploy/scripts/restore_drill.sh` |
| Secrets logged | none |

When CI or staging produces a PASS, **replace** this file contents with the drill script output block (status PASS, duration_sec, timestamps). Until then, backup/DR **must not** be marked production-ready.
