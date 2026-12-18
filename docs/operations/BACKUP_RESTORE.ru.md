# Backup и restore

**Статус:** tooling + CI drill harness есть. **Не** называйте backup production-ready, пока E2E restore drill не **PASS** на вашей топологии. Локально без Docker engine: live drill = **NOT RUN**.

Канон (полная спецификация): [`BACKUP_RESTORE.md`](BACKUP_RESTORE.md).

## Кратко

- Шифрование Fernet; ключ **не** рядом с dump; fingerprint в manifest.
- Retention + защита последней валидной копии (`AIHUB_BACKUP_PROTECT_LAST`).
- Restore: `CONFIRM=YES` + `CONFIRM_TARGET=<project>`; prod-like имена запрещены без `AIHUB_ALLOW_PROD_RESTORE=1`.
- Drill: `./deploy/scripts/restore_drill.sh` → evidence в `docs/releases/RESTORE_DRILL_EVIDENCE.md`.
- Post-check: `scripts/post_restore_verify.py` + ручной login/chat/task после поднятия API.
