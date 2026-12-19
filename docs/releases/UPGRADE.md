# Upgrade notes

**English** | [Русский](UPGRADE.ru.md)

1. Confirm the target versions against [COMPATIBILITY_MATRIX.md](COMPATIBILITY_MATRIX.md).
2. Take a backup (`deploy/scripts/backup.sh`) and record image digests.
3. Pull images by digest, not by mutable `latest`.
4. Run the migrate job once (`AIHUB_AUTO_MIGRATE=0` on API). Alembic head for this line: `0011_user_providers`.
5. Roll API, worker, mcp-gateway, then optional web/bot.
6. Check `/livez`, `/readyz`, login, one chat, one task.
7. Upgrade Extension / IDE independently while `/api/v1` holds.

N−1 upgrade is the previous `0.2.0-pilot` line only. Older than N−1: restore backup, do not claim in-place upgrade.

Ops detail: [operations/UPGRADE_AND_ROLLBACK.md](../operations/UPGRADE_AND_ROLLBACK.md).
