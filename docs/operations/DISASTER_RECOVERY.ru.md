# План disaster recovery

Канон: [`DISASTER_RECOVERY.md`](DISASTER_RECOVERY.md).

Восстановление одного self-hosted hub: escrow secrets → disposable Postgres → `restore.sh` с двойным confirm → `aihub_app` → verify → API smoke → объекты. Continuous PITR **не** default.

Evidence: CI compose drill + `RESTORE_DRILL_EVIDENCE.md`. Без PASS drill backup **не** production-ready.
