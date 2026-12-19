# Rollback notes

**English** | [Русский](ROLLBACK.ru.md)

1. Redeploy the previous known-good image **digests**.
2. Do not move published Git tags and do not overwrite GitHub Releases. Ship a new patch instead.
3. Database restore is a separate confirmed operation (`deploy/scripts/restore.sh`). Do not `DROP DATABASE` or `docker compose down -v`.
4. If a migration is not backward compatible, restore the pre-upgrade backup rather than forcing Alembic downgrade.
5. IDE/Extension rollback is reinstall of the previous VSIX/overlay; automatic downgrade is refused by the updater policy.

A live production rollback drill is **not** claimed by this document.
