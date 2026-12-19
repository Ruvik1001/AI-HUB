# Заметки по обновлению

**Русский** | [English](UPGRADE.md)

1. Сверьте целевые версии с [COMPATIBILITY_MATRIX.ru.md](COMPATIBILITY_MATRIX.ru.md).
2. Снимите backup (`deploy/scripts/backup.sh`) и запишите digest образов.
3. Тяните образы по digest, не по изменяемому `latest`.
4. Один раз выполните migrate (`AIHUB_AUTO_MIGRATE=0` у API). Alembic head этой линии: `0011_user_providers`.
5. Выкатите API, worker, mcp-gateway, затем опционально web/bot.
6. Проверьте `/livez`, `/readyz`, login, один chat, одну task.
7. Extension / IDE обновляйте независимо, пока держится `/api/v1`.

Upgrade N−1 — только предыдущая линия `0.2.0-pilot`. Старше N−1: restore backup, in-place upgrade не заявляется.

Подробности ops: [operations/UPGRADE_AND_ROLLBACK.ru.md](../operations/UPGRADE_AND_ROLLBACK.ru.md).
