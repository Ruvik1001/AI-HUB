# AI-HUB 0.3.0-pilot preview notes

This is a **preview / dedicated pilot** release candidate, not production GA and not Stable.

## Versions

- Backend: `0.3.0-pilot`
- IDE: `0.2.0-preview`
- Extension: `ai-hub.ai-hub` `0.6.0`
- Local Runtime: `0.1.0`
- Bundle schema: `1`
- Code-OSS pin: `1.151.0`
- Alembic head: `0011_user_providers`

## Highlights

- Per-user OpenAI-compatible providers with server-side secrets, LAN consent, and paired-node list/revoke
- Chat can route a turn to `user_provider_id` or a paired `local_device_id`
- Durable task wait (`POST /api/v1/tasks/{id}/wait`) and SSE monitor (`GET /api/v1/tasks/{id}/events`)
- Opt-in workstation computer-use grants; execution stays on the user machine
- Runtime images rebased to Debian Trixie / `python:3.12-slim-trixie`; Trivy CRITICAL remains fail-closed
- Production remains `HUB_MODE=dedicated`, `AIHUB_AUTO_MIGRATE=0`

## Not claimed

- Production readiness, multi-tenant SaaS, Stable channel
- Signed images (no Cosign evidence)
- Desktop IDE installers (`claimed` is empty)
- Open VSX gallery publish
- Dedicated server deploy (blocked until access rotation and non-root SSH)

Russian: [RELEASE_NOTES.ru.md](RELEASE_NOTES.ru.md).
