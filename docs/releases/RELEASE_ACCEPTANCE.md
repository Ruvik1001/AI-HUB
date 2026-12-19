# Release acceptance

**English** | [Русский](RELEASE_ACCEPTANCE.ru.md)

Date (UTC): 2026-12-19

| Item | State |
|------|-------|
| Independent versions + contract matrix | IMPLEMENTED; local `check_release_matrix.py` required in CI |
| Alembic head | `0011_user_providers` (from versions tree) |
| Hub release workflow GHCR push + digest pull-back | [50506496586](https://github.com/Ruvik1001/AI-HUB/actions/runs/50506496586) pushed Trixie images, pulled by digest, Trivy CRITICAL 0, published `v0.3.0-pilot`. Gate not weakened. |
| Overwrite / `--clobber` / tag move | Refused by workflow |
| GitHub Releases | Hub preview: https://github.com/Ruvik1001/AI-HUB/releases/tag/v0.3.0-pilot . IDE preview: https://github.com/Ruvik1001/AI-HUB-IDE/releases/tag/ide-v0.2.1-preview%2Boss.1.151.0 . Older IDE tags were not moved. |
| Signing | Hub images unsigned (Cosign UNVERIFIED). IDE preview manifest signed with self-signed update key. Stable refused. |
| Stable | **refused** |
| Open VSX | **not published** (no confirmed publisher authorization) |
| Desktop installers | **not claimed** |
| Backend posture | dedicated pilot, **not** production GA |

No Stable URL exists. Preview publish is a separate controlled dispatch after this workflow commit is green on its SHA.

Blockers: empty signing secrets; installer smoke not claimed; Hub preview GitHub Release **not published** because Trivy CRITICAL remains fail-closed on Debian 12 (`zlib1g` CVE-2023-45853 `will_not_fix`, plus ffmpeg/mbedtls/sqlite/libxml2/glib). Next image step is a base-distro rebase, not a weaker scan.
