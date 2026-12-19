# Заметки по откату

**Русский** | [English](ROLLBACK.md)

1. Повторно разверните предыдущие known-good **digest** образов.
2. Не перемещайте опубликованные Git tags и не перезаписывайте GitHub Releases. Исправление — новая patch-версия.
3. Restore БД — отдельная подтверждённая операция (`deploy/scripts/restore.sh`). Не выполняйте `DROP DATABASE` и `docker compose down -v`.
4. Если миграция необратима, восстановите backup до обновления, а не форсируйте Alembic downgrade.
5. Откат IDE/Extension — переустановка предыдущего VSIX/overlay; автоматический downgrade запрещён политикой updater.

Живой production rollback drill этим документом **не** заявляется.
