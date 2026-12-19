# Приёмка релиза

**Русский** | [English](RELEASE_ACCEPTANCE.md)

Дата (UTC): 2026-12-19

| Пункт | Состояние |
|------|-----------|
| Независимые версии + матрица контракта | IMPLEMENTED; локальный `check_release_matrix.py` обязателен в CI |
| Alembic head | `0011_user_providers` (из дерева versions) |
| Hub release workflow: GHCR push + pull-back по digest | [50506496586](https://github.com/Ruvik1001/AI-HUB/actions/runs/50506496586) запушил Trixie images, pull по digest, Trivy CRITICAL 0, опубликовал `v0.3.0-pilot`. Gate не ослаблялся. |
| Overwrite / `--clobber` / перемещение tag | Workflow отказывает |
| GitHub Releases | Hub preview: https://github.com/Ruvik1001/AI-HUB/releases/tag/v0.3.0-pilot . IDE preview: https://github.com/Ruvik1001/AI-HUB-IDE/releases/tag/ide-v0.2.1-preview%2Boss.1.151.0 . Старые IDE tags не перемещались. |
| Подпись | Образы Hub unsigned (Cosign UNVERIFIED). Preview-манифест IDE подписан самоподписанным update key. Stable отказ. |
| Stable | **отказ** |
| Open VSX | **не опубликован** (нет подтверждённой publisher authorization) |
| Desktop installers | **не заявлены** |
| Поза Backend | dedicated pilot, **не** production GA |

URL Stable нет. Preview publish — отдельный контролируемый dispatch после зелёного CI на SHA этого workflow.

Блокеры: пустые signing secrets; installer smoke не заявлен; Hub preview GitHub Release **не опубликован**, потому что Trivy CRITICAL остаётся fail-closed на Debian 12 (`zlib1g` CVE-2023-45853 `will_not_fix`, плюс ffmpeg/mbedtls/sqlite/libxml2/glib). Следующий шаг образов — rebase базового дистрибутива, без ослабления scan.
