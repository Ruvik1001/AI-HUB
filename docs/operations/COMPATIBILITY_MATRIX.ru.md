# Матрица совместимости

Независимые версии: Backend `0.3.1-pilot`, IDE `0.2.2-preview`, Extension `0.6.0`, Local Runtime `0.1.0`, схема bundle `1`. Pin Code-OSS `1.151.0` — движок хоста, не версия продукта IDE. Alembic head `0011_user_providers`. SoT: [contracts/HUB_IDE_CONTRACT.json](../contracts/HUB_IDE_CONTRACT.json).

| Релиз hub | Мин. Postgres | Redis | Alembic head (пакет) | Автомиграция API | Примечания |
|-------------|--------------|-------|--------------------------|------------------|-------|
| 0.3.x-pilot | 16 (+ образ pgvector) | 7.x | `0011_user_providers` | prod: выкл. | Compose prod/scale |
| main (dev) | 16 | 7.x | head workspace | вкл. | Локальный compose |

См. также [releases/COMPATIBILITY_MATRIX.md](../releases/COMPATIBILITY_MATRIX.md), [contracts/HUB_IDE_CONTRACT.json](../contracts/HUB_IDE_CONTRACT.json).

## Клиентские поверхности

| Клиент | Совместимый API |
|--------|----------------|
| Web (тот же релиз) | `/api/v1` |
| Расширение VS Code / AI-HUB `0.6.0` (prev `0.5.4` best-effort) | `/api/v1` JWT SecretStorage |
| Telegram-бот (тот же релиз) | внутренний bot secret + API |

## Пин IDE host (проверено)

Code-OSS upstream `1.151.0` / SHA `b0a88f1ae0e77a6c2f8c67a67ff4f514ab307a97` / Node `24.22.3` / Electron `43.8.13` — см. IDE `UPSTREAM` и contract JSON.

## Продвижение образов

Staging и production **должны** запускать идентичный digest образа для каждого процесса (`api`, `worker`, `migrate`, `artifact`, `web`). Теги — только изменяемые метки; digest — единица продвижения.
