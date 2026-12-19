# Приёмка релиза

**Русский** | [English](RELEASE_ACCEPTANCE.md)

Дата (UTC): 2026-12-19

| Пункт | Состояние |
|------|-----------|
| Независимые версии + матрица контракта | IMPLEMENTED; локальный `check_release_matrix.py` обязателен в CI |
| Alembic head | `0011_user_providers` (из дерева versions) |
| Hub release workflow: GHCR push + pull-back по digest | [50520006041](https://github.com/Ruvik1001/AI-HUB/actions/runs/50520006041) запушил Trixie images, pull по digest, Trivy CRITICAL 0, опубликовал `v0.3.1-pilot`. Gate не ослаблялся. |
| Overwrite / `--clobber` / перемещение tag | Workflow отказывает |
| GitHub Releases | Hub preview: https://github.com/Ruvik1001/AI-HUB/releases/tag/v0.3.1-pilot . IDE preview: https://github.com/Ruvik1001/AI-HUB-IDE/releases/tag/ide-v0.2.2-preview%2Boss.1.151.0 . Старые tags `v0.3.0-pilot`, `ide-v0.1.0-preview+oss.1.151.0`, `ide-v0.2.0-preview+oss.1.151.0` и `ide-v0.2.1-preview+oss.1.151.0` не перемещались. |
| Подпись | Образы Hub unsigned (Cosign UNVERIFIED). Preview-манифест IDE подписан самоподписанным update key. Stable отказ. |
| Stable | **отказ** |
| Open VSX | **не опубликован** (нет подтверждённой publisher authorization) |
| Desktop installers | **не заявлены** |
| Поза Backend | dedicated pilot, **не** production GA |

URL Stable нет. Preview publish — отдельный контролируемый tag после зелёного CI на SHA релиза.

Блокеры: Cosign остаётся UNVERIFIED; installer smoke не заявлен; dedicated server deploy остаётся BLOCKED до ротации доступа и non-root SSH.
