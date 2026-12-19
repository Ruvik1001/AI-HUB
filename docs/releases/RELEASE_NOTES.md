# AI-HUB 0.3.2-pilot preview notes

This is a **preview / dedicated pilot** release candidate, not production GA and not Stable.

## Versions

- Backend: `0.3.2-pilot`
- IDE: `0.2.3-preview`
- Extension: `ai-hub.ai-hub` `0.6.0`
- Local Runtime: `0.1.0`
- Bundle schema: `1`
- Code-OSS pin: `1.151.0`
- Alembic head: `0011_user_providers`

## Highlights

- Hub web login, chat, and navigation chrome redesigned
- Worker heartbeat refreshes while the process is alive so `/readyz` stays healthy
- Per-user OpenAI-compatible providers with server-side secrets, LAN consent, and paired-node list/revoke
- Chat can route a turn to `user_provider_id` or a paired `local_device_id`
- Durable task wait (`POST /api/v1/tasks/{id}/wait`) and SSE monitor (`GET /api/v1/tasks/{id}/events`)
- Runtime images remain on Debian Trixie / `python:3.12-slim-trixie`; Trivy CRITICAL remains fail-closed
- Preview GitHub Release includes source archives and `docker save` image tarballs; GHCR digests stay in `release-manifest.json`
- Production remains `HUB_MODE=dedicated`, `AIHUB_AUTO_MIGRATE=0`

## Not claimed

- Production readiness, multi-tenant SaaS, Stable channel
- Signed images (no Cosign evidence)
- Desktop IDE installers (`claimed` is empty)
- Open VSX gallery publish
- Dedicated server deploy (blocked until access rotation and non-root SSH)

The previous tags `v0.3.0-pilot` and `v0.3.1-pilot` stay published and must not be overwritten.

Russian: [RELEASE_NOTES.ru.md](RELEASE_NOTES.ru.md).
