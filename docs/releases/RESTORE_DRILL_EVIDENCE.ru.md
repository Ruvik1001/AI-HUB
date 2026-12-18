# Evidence restore drill

| Поле | Значение |
|-------|--------|
| Дата (UTC) | 2026-12-18 |
| Status | **NOT RUN** |
| Причина | Docker engine на audit host не подтверждён |
| CI | job `compose` → `restore_drill.sh` |
| RTO/RPO | n/a |

Пока нет PASS — backup/DR **не** production-ready. Канон: [`RESTORE_DRILL_EVIDENCE.md`](RESTORE_DRILL_EVIDENCE.md).
