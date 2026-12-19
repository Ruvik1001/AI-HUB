# Rollback

**Русский** | [English](ROLLBACK.md)

Container rollback заново выкатывает предыдущие known-good digest образов. Git tags не двигаются, тома не удаляются.

```bash
./deploy/scripts/rollback.sh --instance myhub --dry-run
# экспортировать предыдущие digest AIHUB_IMAGE_*, затем:
./deploy/scripts/rollback.sh --instance myhub
```

Откат схемы/данных — подтверждённый restore:

```bash
CONFIRM=YES CONFIRM_TARGET=aihub-myhub ./deploy/scripts/restore.sh backups/<dump>
```

Не использовать `alembic downgrade` как production rollback. Если миграция несовместима назад, восстановить dump до обновления. См. также [../releases/ROLLBACK.ru.md](../releases/ROLLBACK.ru.md).
