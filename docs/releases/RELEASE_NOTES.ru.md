# Заметки preview AI-HUB 0.2.0-pilot

Это **preview / dedicated pilot**, не production GA и не Stable.

## Версии

- Backend: `0.2.0-pilot`
- IDE: `0.1.0-preview`
- Extension: `ai-hub.ai-hub` `0.5.4`
- Local Runtime: `0.1.0`
- Схема bundle: `1`
- Pin Code-OSS: `1.151.0`
- Alembic head: `0010_job_envelope`

## Основное

- Независимые версии компонентов и проверяемая матрица совместимости
- Release workflow собирает deployable images, может пушить GHCR по digest и отказывается от overwrite
- Production остаётся `HUB_MODE=dedicated`, `AIHUB_AUTO_MIGRATE=0`

## Не заявлено

- Production readiness, multi-tenant SaaS, канал Stable
- Подписанные images (нет доказательств Cosign)
- Desktop installers IDE (`claimed` пуст)
- Публикация в Open VSX

English: [RELEASE_NOTES.md](RELEASE_NOTES.md).
