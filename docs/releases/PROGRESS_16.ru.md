# PROGRESS — Промпт 16 (релиз / цепочка поставок)

| Поле | Значение |
|------|----------|
| Дата (UTC) | 2026-12-18 |
| Промпт | user PROMPT 16 |
| Статус | **DONE_WITH_LIMITATIONS** |
| Публикация тега / GHCR | **NOT RUN** |
| Cosign / attestations | **UNVERIFIED** |
| Push | не выполнялся (Rule 10) |

## Суть

Воспроизводимый SemVer, locked deps, P0-гейты CI/release, SBOM/checksums, license policy, expand/contract миграции, OSS-документы — без заявления signed GA.

## Ограничения

- Cosign/OIDC на publish не прогонялись
- Полный Trivy+Syft на образах — в `release.yml` (tag/dispatch)
- Down-migration не обещаем; upgrade path N=1
- Канал stable / GA signing **не** заявлен

Канон: [PROGRESS_16.md](PROGRESS_16.md).
