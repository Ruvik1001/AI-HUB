# Release acceptance

**English** | [Русский](RELEASE_ACCEPTANCE.ru.md)

Date (UTC): 2026-12-19

| Item | State |
|------|-------|
| Independent versions + contract matrix | IMPLEMENTED; local `check_release_matrix.py` required in CI |
| Alembic head | `0010_job_envelope` (from versions tree) |
| Hub release workflow GHCR push + digest pull-back | IMPLEMENTED; live GHCR publish **NOT RUN** in this iteration |
| Overwrite / `--clobber` / tag move | Refused by workflow |
| GitHub Releases | **none published** (`gh release list` empty) |
| Signing | **unsigned**; secrets count 0; environments count 0 |
| Stable | **refused** |
| Open VSX | **not published** (no confirmed publisher authorization) |
| Desktop installers | **not claimed** |
| Backend posture | dedicated pilot, **not** production GA |

No Stable URL exists. Preview publish is a separate controlled dispatch after this workflow commit is green on its SHA.

Blockers: empty signing secrets; installer smoke not claimed; GHCR package permissions unverified until a publish run.
