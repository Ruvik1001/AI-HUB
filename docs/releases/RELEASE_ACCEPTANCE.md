# Release acceptance

**English** | [Русский](RELEASE_ACCEPTANCE.ru.md)

Date (UTC): 2026-12-19

| Item | State |
|------|-------|
| Independent versions + contract matrix | IMPLEMENTED; local `check_release_matrix.py` required in CI |
| Alembic head | `0010_job_envelope` (from versions tree) |
| Hub release workflow GHCR push + digest pull-back | Run [50472459236](https://github.com/Ruvik1001/AI-HUB/actions/runs/50472459236) failed on Docker Hub tag scope. Retry [50473189385](https://github.com/Ruvik1001/AI-HUB/actions/runs/50473189385) pushed images and pulled them back by digest, then failed because Trivy `v0.67.2` tarball is 404. Pin scanner to `v0.77.0` and retry. CRITICAL gate stays fail-closed. |
| Overwrite / `--clobber` / tag move | Refused by workflow |
| GitHub Releases | Hub preview **not published** (failed GHCR tag scope). IDE preview: https://github.com/Ruvik1001/AI-HUB-IDE/releases/tag/ide-v0.1.0-preview%2Boss.1.151.0 |
| Signing | **unsigned**; secrets count 0; environments count 0 |
| Stable | **refused** |
| Open VSX | **not published** (no confirmed publisher authorization) |
| Desktop installers | **not claimed** |
| Backend posture | dedicated pilot, **not** production GA |

No Stable URL exists. Preview publish is a separate controlled dispatch after this workflow commit is green on its SHA.

Blockers: empty signing secrets; installer smoke not claimed; GHCR package permissions unverified until a publish run.
