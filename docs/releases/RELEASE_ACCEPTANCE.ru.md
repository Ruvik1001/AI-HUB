# Приёмка релиза

**Русский** | [English](RELEASE_ACCEPTANCE.md)

Дата (UTC): 2026-12-19

| Пункт | Состояние |
|------|-----------|
| Независимые версии + матрица контракта | IMPLEMENTED; локальный `check_release_matrix.py` обязателен в CI |
| Alembic head | `0010_job_envelope` (из дерева versions) |
| Hub release workflow: GHCR push + pull-back по digest | Push/pull-back GHCR сработали на [50473189385](https://github.com/Ruvik1001/AI-HUB/actions/runs/50473189385) и [50474101788](https://github.com/Ruvik1001/AI-HUB/actions/runs/50474101788). Publish остановился на fail-closed Trivy CRITICAL для `aihub-api:rc` (пакеты Debian 12, включая ffmpeg/mbedtls/zlib). Сделан OS upgrade образа; gate не ослаблялся. |
| Overwrite / `--clobber` / перемещение tag | Workflow отказывает |
| GitHub Releases | Hub preview **не опубликован** (ошибка scope тега GHCR). IDE preview: https://github.com/Ruvik1001/AI-HUB-IDE/releases/tag/ide-v0.1.0-preview%2Boss.1.151.0 |
| Подпись | **unsigned**; secrets = 0; environments = 0 |
| Stable | **отказ** |
| Open VSX | **не опубликован** (нет подтверждённой publisher authorization) |
| Desktop installers | **не заявлены** |
| Поза Backend | dedicated pilot, **не** production GA |

URL Stable нет. Preview publish — отдельный контролируемый dispatch после зелёного CI на SHA этого workflow.

Блокеры: пустые signing secrets; installer smoke не заявлен; Hub preview GitHub Release **не опубликован**, потому что Trivy CRITICAL остаётся fail-closed на Debian 12 (`zlib1g` CVE-2023-45853 `will_not_fix`, плюс ffmpeg/mbedtls/sqlite/libxml2/glib). Следующий шаг образов — rebase базового дистрибутива, без ослабления scan.
