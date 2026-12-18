# Матрица совместимости — RC 2026-12-18

Авторитетный источник для этого release candidate. Копия для ops также в [operations/COMPATIBILITY_MATRIX.md](../operations/COMPATIBILITY_MATRIX.md) (при promote поддерживайте синхронизацию).

## Стек платформы

| Релиз Hub | Min Postgres | Redis | Alembic | API auto-migrate | Примечания |
|-------------|--------------|-------|---------|------------------|------------|
| `0.2.0-pilot` / `main` RC | 16 (+ образ pgvector при использовании) | 7.x | workspace / release-tagged head | **prod: off** (`AIHUB_AUTO_MIGRATE=0`) | Single-hub или выделенная БД на hub |

## Образы процессов

Staging и production **должны** запускать идентичные digest на процесс (`api`, `worker`, `migrate`, `artifact`, `web`, `bot`). Теги — только метки.

## Клиент ↔ API

| Клиент | Версия | API | Auth | Статус |
|--------|---------|-----|------|--------|
| Web (тот же релиз) | с образом Platform | `/api/v1` | session/JWT как в поставке | beta |
| Расширение AI-HUB (IDE или дерево vscode-extension) | `0.5.x` | `/api/v1` | JWT SecretStorage | beta |
| Telegram bot | тот же релиз | внутренний bot secret + API | bot token | beta |
| Внешние MCP-клиенты | n/a | hub MCP grants | grant scopes | experimental/beta |

Несовместимый сервер: расширение показывает понятную диагностику (`livez`/`readyz`/capabilities) — см. AI-HUB-IDE `docs/api-matrix.md`.

## IDE ↔ Code-OSS

| IDE overlay | Upstream tag | Upstream SHA | Node | Electron pin | Заявленные артефакты |
|-------------|--------------|--------------|------|--------------|-------------------|
| `749ee58` и позже | `1.107.1` | `994fd12f8d3a5aa16f17d42c041e5809167e845a` | 22.20.0 | 39.2.3 | linux-x64, windows-x64 **overlay-package** |

IDE обновляется **независимо** от Platform. Поддерживаемая пара для этого RC: Platform `0.2.0-pilot` + extension `0.5.3`.

## Gallery / updates

| Поверхность | Источник | Подпись |
|---------|--------|---------|
| Extensions | Open VSX или bundled allowlist | Целостность пакета через host; Marketplace **запрещён** |
| Канал обновлений IDE overlay | `preview` / `nightly` / `stable` | `stable` требует ключ манифеста Ed25519 |

## Явные несовместимости

- Клиенты/эндпоинты Microsoft VS Code Marketplace с product.json AI-HUB IDE
- Расширение `0.5.x` против hub без `/api/v1` без compatibility shim
- Общий multi-hub Postgres без remediation SF-01