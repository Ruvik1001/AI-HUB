# PROGRESS — Prompt 03 (BACKUP / DR / RESTORE)

| Field | Value |
|-------|--------|
| Date (UTC) | 2026-12-18 |
| Prompt | `tmp/prompts/03_HUB_BACKUP_DR_RESTORE.md` |
| Status | **DONE_WITH_LIMITATIONS** |
| Live restore drill | **NOT RUN** (Docker engine not verified on this host) |
| Push | not performed (Rule 10) |

## Scope

Verifiable backup/restore/DR procedure: encrypted dumps, manifests, retention protect-last, key escrow rules, restore guards, disposable drill + CI harness, honest evidence.

## Implemented

- `ai_hub_core.backup_crypto` — manifest v2, prune protect-last, key colocation refuse, fingerprints
- `deploy/scripts/backup.sh` — full manifest, optional hub-files tar, prune, fail-closed
- `deploy/scripts/restore.sh` — decrypt, checksum, `CONFIRM`+`CONFIRM_TARGET`, prod-name guard
- `deploy/scripts/restore_drill.sh` — seed marker, wipe+restore, evidence file, duration
- `scripts/post_restore_verify.py`
- CI compose job updated for drill
- Docs: BACKUP_RESTORE, DISASTER_RECOVERY, RESTORE_DRILL_EVIDENCE, runbook `backup-failed`, alerts
- Tests: expanded `test_backup_crypto.py`
- Capability `backup_restore: beta` (not ready)

## Tests

| Command | Result |
|---------|--------|
| `pytest tests/test_backup_crypto.py` | run below |
| `./deploy/scripts/restore_drill.sh` | **NOT RUN** locally |
| CI compose restore_drill | harness present; PASS only when CI green |

## Security / ops impact

- Accidental prod restore harder (dual confirm + name guard).
- Keys must not sit beside dumps.
- Durability still **not** production-ready without PASS evidence.

## Migration / rollout

Operators: adopt new backup.sh; store keys offline; run drill on staging; replace `RESTORE_DRILL_EVIDENCE.md` on PASS.

## Next

Prompt **04** MCP. G-03 remains Partial until CI/staging drill PASS.
