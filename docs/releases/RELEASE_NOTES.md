# AI-HUB 0.2.0-pilot preview notes

This is a **preview / dedicated pilot** release candidate, not production GA and not Stable.

## Versions

- Backend: `0.2.0-pilot`
- IDE: `0.1.0-preview`
- Extension: `ai-hub.ai-hub` `0.5.4`
- Local Runtime: `0.1.0`
- Bundle schema: `1`
- Code-OSS pin: `1.151.0`
- Alembic head: `0010_job_envelope`

## Highlights

- Independent component versions and a checked compatibility matrix
- Release workflow builds deployable images, can push GHCR by digest, and refuses overwrite
- Production remains `HUB_MODE=dedicated`, `AIHUB_AUTO_MIGRATE=0`

## Not claimed

- Production readiness, multi-tenant SaaS, Stable channel
- Signed images (no Cosign evidence)
- Desktop IDE installers (`claimed` is empty)
- Open VSX gallery publish

Russian: [RELEASE_NOTES.ru.md](RELEASE_NOTES.ru.md).
