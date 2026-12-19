# Заметки preview AI-HUB 0.3.1-pilot

Это **preview / dedicated pilot**, не production GA и не Stable.

## Версии

- Backend: `0.3.1-pilot`
- IDE: `0.2.2-preview`
- Extension: `ai-hub.ai-hub` `0.6.0`
- Local Runtime: `0.1.0`
- Схема bundle: `1`
- Pin Code-OSS: `1.151.0`
- Alembic head: `0011_user_providers`

## Основное

- Редизайн веб-логина, чата и навигации Hub
- Worker heartbeat обновляется, пока процесс жив, чтобы `/readyz` оставался healthy
- Пользовательские OpenAI-compatible провайдеры с секретами на сервере, согласием на LAN и списком/отзывом узлов
- Чат может направить ход на `user_provider_id` или сопряжённый `local_device_id`
- Wait (`POST /api/v1/tasks/{id}/wait`) и SSE monitor (`GET /api/v1/tasks/{id}/events`)
- Runtime images остаются на Debian Trixie / `python:3.12-slim-trixie`; Trivy CRITICAL по-прежнему fail-closed
- Preview GitHub Release включает архивы исходников и image tarball `docker save`; digest GHCR остаются в `release-manifest.json`
- Production остаётся `HUB_MODE=dedicated`, `AIHUB_AUTO_MIGRATE=0`

## Не заявлено

- Production readiness, multi-tenant SaaS, канал Stable
- Подписанные images (нет доказательств Cosign)
- Desktop installers IDE (`claimed` пуст)
- Публикация в Open VSX
- Dedicated server deploy (закрыт до ротации доступа и non-root SSH)

Предыдущие теги `v0.3.0-pilot` и `v0.3.1-pilot` остаются опубликованными и не перезаписываются.

English: [RELEASE_NOTES.md](RELEASE_NOTES.md).
