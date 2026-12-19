# Release acceptance

**English** | [Русский](RELEASE_ACCEPTANCE.ru.md)

Date (UTC): 2026-12-19

| Item | State |
|------|-------|
| Independent versions + contract matrix | IMPLEMENTED; local `check_release_matrix.py` required in CI |
| Alembic head | `0011_user_providers` (from versions tree) |
| Hub release workflow GHCR push + digest pull-back | [50520006041](https://github.com/Ruvik1001/AI-HUB/actions/runs/50520006041) pushed Trixie images, pulled by digest, Trivy CRITICAL 0, published `v0.3.1-pilot`. Gate not weakened. |
| Overwrite / `--clobber` / tag move | Refused by workflow |
| GitHub Releases | Hub preview: https://github.com/Ruvik1001/AI-HUB/releases/tag/v0.3.1-pilot . IDE preview: https://github.com/Ruvik1001/AI-HUB-IDE/releases/tag/ide-v0.2.2-preview%2Boss.1.151.0 . Older tags `v0.3.0-pilot`, `ide-v0.1.0-preview+oss.1.151.0`, `ide-v0.2.0-preview+oss.1.151.0`, and `ide-v0.2.1-preview+oss.1.151.0` were not moved. |
| Signing | Hub images unsigned (Cosign UNVERIFIED). IDE preview manifest signed with self-signed update key. Stable refused. |
| Stable | **refused** |
| Open VSX | **not published** (no confirmed publisher authorization) |
| Desktop installers | **not claimed** |
| Backend posture | dedicated pilot, **not** production GA |

No Stable URL exists. Preview publish is a separate controlled tag after CI is green on the release SHA.

Blockers: Cosign remains UNVERIFIED; installer smoke not claimed; dedicated server deploy stays BLOCKED until access rotation and non-root SSH.
