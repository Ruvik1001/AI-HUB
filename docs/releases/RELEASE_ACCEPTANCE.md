# Release acceptance

**English** | [Русский](RELEASE_ACCEPTANCE.ru.md)

Date (UTC): 2026-12-19

| Item | State |
|------|-------|
| Independent versions + contract matrix | IMPLEMENTED; local `check_release_matrix.py` required in CI |
| Alembic head | `0010_job_envelope` (from versions tree) |
| Hub release workflow GHCR push + digest pull-back | GHCR push/pull-back worked on [50473189385](https://github.com/Ruvik1001/AI-HUB/actions/runs/50473189385) and [50474101788](https://github.com/Ruvik1001/AI-HUB/actions/runs/50474101788). Publish stopped at fail-closed Trivy CRITICAL on `aihub-api:rc` (Debian 12 packages including ffmpeg/mbedtls/zlib). Image OS upgrade attempted; gate not weakened. |
| Overwrite / `--clobber` / tag move | Refused by workflow |
| GitHub Releases | Hub preview **not published** (failed GHCR tag scope). IDE preview: https://github.com/Ruvik1001/AI-HUB-IDE/releases/tag/ide-v0.1.0-preview%2Boss.1.151.0 |
| Signing | **unsigned**; secrets count 0; environments count 0 |
| Stable | **refused** |
| Open VSX | **not published** (no confirmed publisher authorization) |
| Desktop installers | **not claimed** |
| Backend posture | dedicated pilot, **not** production GA |

No Stable URL exists. Preview publish is a separate controlled dispatch after this workflow commit is green on its SHA.

Blockers: empty signing secrets; installer smoke not claimed; Hub preview GitHub Release **not published** because Trivy CRITICAL remains fail-closed on Debian 12 (`zlib1g` CVE-2023-45853 `will_not_fix`, plus ffmpeg/mbedtls/sqlite/libxml2/glib). Next image step is a base-distro rebase, not a weaker scan.
