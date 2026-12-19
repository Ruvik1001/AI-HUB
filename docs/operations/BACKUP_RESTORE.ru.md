# Backup и restore

**Статус:** tooling + CI **marker** drill (alembic `0010_job_envelope` + `drill_marker`). **Не** production-ready, пока полный dump restore + API smoke не **PASS** на staging. Без Docker: live drill = **NOT RUN**.

Канон (полная спецификация): [`BACKUP_RESTORE.md`](BACKUP_RESTORE.md).

## Кратко

- Шифрование Fernet; ключ **не** рядом с dump; fingerprint в manifest.
- Retention + защита последней валидной копии (`AIHUB_BACKUP_PROTECT_LAST`).
- Restore: `CONFIRM=YES` + `CONFIRM_TARGET=<project>`; prod-like имена запрещены без `AIHUB_ALLOW_PROD_RESTORE=1`.
- Drill: `./deploy/scripts/restore_drill.sh` → evidence в `docs/releases/RESTORE_DRILL_EVIDENCE.md`.
- Post-check: `scripts/post_restore_verify.py` + ручной login/chat/task после поднятия API.
