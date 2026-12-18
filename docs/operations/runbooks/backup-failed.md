# Runbook — backup job failed

## Symptoms

- Cron/`backup.sh` exited non-zero
- Alert `backup_job_failed`
- Missing/new dump in backup directory

## Actions

1. Read job logs (no secrets). Confirm whether `pg_dump`, encryption, or object tar failed.
2. Do **not** delete the last valid dump (`AIHUB_BACKUP_PROTECT_LAST`).
3. Fix connectivity / disk / key escrow; re-run backup.
4. Verify new `.meta.json` sha256 and `encrypted`/`key_fingerprint`.
5. Schedule restore drill on disposable project if last successful drill > retention window.

## Related

[BACKUP_RESTORE.md](../BACKUP_RESTORE.md)
