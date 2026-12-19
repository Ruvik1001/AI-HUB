# Rollback

**English** | [Русский](ROLLBACK.ru.md)

Container rollback redeploys the previous known-good image digests. It does not move Git tags and does not delete volumes.

```bash
./deploy/scripts/rollback.sh --instance myhub --dry-run
# export previous AIHUB_IMAGE_* digests, then:
./deploy/scripts/rollback.sh --instance myhub
```

Schema/data rollback is a confirmed restore:

```bash
CONFIRM=YES CONFIRM_TARGET=aihub-myhub ./deploy/scripts/restore.sh backups/<dump>
```

Do not run `alembic downgrade` as the production rollback path. If a migration is not backward compatible, restore the pre-upgrade dump. See also [../releases/ROLLBACK.md](../releases/ROLLBACK.md).
