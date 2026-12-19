# Приёмка релиза

**Русский** | [English](RELEASE_ACCEPTANCE.md)

Дата (UTC): 2026-12-19

| Пункт | Состояние |
|------|-----------|
| Независимые версии + матрица контракта | IMPLEMENTED; локальный `check_release_matrix.py` обязателен в CI |
| Alembic head | `0010_job_envelope` (из дерева versions) |
| Hub release workflow: GHCR push + pull-back по digest | Run [50472459236](https://github.com/Ruvik1001/AI-HUB/actions/runs/50472459236) упал на scope тега Docker Hub. Повтор [50473189385](https://github.com/Ruvik1001/AI-HUB/actions/runs/50473189385) запушил images и скачал их по digest, затем упал: tarball Trivy `v0.67.2` даёт 404. Pin сканера на `v0.77.0` и повтор. Gate CRITICAL остаётся fail-closed. |
| Overwrite / `--clobber` / перемещение tag | Workflow отказывает |
| GitHub Releases | Hub preview **не опубликован** (ошибка scope тега GHCR). IDE preview: https://github.com/Ruvik1001/AI-HUB-IDE/releases/tag/ide-v0.1.0-preview%2Boss.1.151.0 |
| Подпись | **unsigned**; secrets = 0; environments = 0 |
| Stable | **отказ** |
| Open VSX | **не опубликован** (нет подтверждённой publisher authorization) |
| Desktop installers | **не заявлены** |
| Поза Backend | dedicated pilot, **не** production GA |

URL Stable нет. Preview publish — отдельный контролируемый dispatch после зелёного CI на SHA этого workflow.

Блокеры: пустые signing secrets; installer smoke не заявлен; права GHCR packages не подтверждены до publish run.
