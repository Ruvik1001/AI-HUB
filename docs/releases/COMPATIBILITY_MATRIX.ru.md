# Матрица совместимости — RC 2026-12-18

Авторитетный источник для этого release candidate. Копия для ops также в [operations/COMPATIBILITY_MATRIX.md](../operations/COMPATIBILITY_MATRIX.md) (при promote поддерживайте синхронизацию).

**Единый SoT для пинов Hub ↔ IDE:** [contracts/HUB_IDE_CONTRACT.json](../contracts/HUB_IDE_CONTRACT.json) (зеркало в AI-HUB-IDE). Матрица должна отражать **проверенное** поведение, не намерение.

## Независимые версии

| Компонент | Authority | Текущая | Примечание |
|-----------|-----------|---------|------------|
| Backend / services | `VERSION` | `0.2.0-pilot` | Dedicated pilot, не production GA |
| AI-HUB IDE | `IDE_VERSION` | `0.1.0-preview` | Независимо от Backend и от pin Code-OSS |
| Extension `ai-hub.ai-hub` | `extensions/ai-hub/package.json` | `0.5.4` | Previous best-effort `0.5.3` |
| Local Runtime | `RUNTIME_VERSION` | `0.1.0` | Loopback runtime API `1.0.0` |
| Deployment bundle/config schema | `deploy/BUNDLE_SCHEMA` | `1` | Контракт Compose + scripts |
| Code-OSS host pin | `UPSTREAM` | `1.151.0` | Pin движка, **не** версия продукта IDE |
| Alembic head | `packages/core/alembic/versions` | `0010_job_envelope` | Проверяет `scripts/check_release_matrix.py` |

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
| Расширение AI-HUB (IDE или дерево vscode-extension) | `0.5.4` (prev best-effort `0.5.3`) | `/api/v1` | JWT SecretStorage | beta |
| Telegram bot | тот же релиз | внутренний bot secret + API | bot token | beta |
| Внешние MCP-клиенты | n/a | hub MCP grants | grant scopes | experimental/beta |

Несовместимый сервер: расширение показывает понятную диагностику (`livez`/`readyz`/capabilities + 401/403/429/5xx) — см. AI-HUB-IDE `docs/api-matrix.md`.

## Expand / contract

| Тип изменения | Политика |
|-------------|--------|
| Аддитивные JSON-поля на `/api/v1` | OK без bump `apiMajor` |
| Удаление / переименование / type break | Deprecation ≥1 pilot/rc; CHANGELOG; затем удаление |
| Breaking major | Новый `/api/v{N}`; отказ silent старым клиентам |

## Пары Hub ↔ IDE (проверенное поведение)

| Пара | Hub | Extension | Host | Evidence |
|------|-----|-----------|------|----------|
| current ↔ current | `0.2.0-pilot` | `0.5.4` | Code-OSS `1.151.0` | contract unit + package pins |
| current Hub ↔ previous IDE | `0.2.0-pilot` | `0.5.3` | `>=1.90.0` | matrix policy (best-effort) |
| new IDE ↔ oldest Hub | `0.2.0` | `0.5.4` | `1.151.0` | matrix policy при `/api/v1` |

Live E2E девяти сценариев: [E2E_HUB_IDE_21.md](E2E_HUB_IDE_21.md) — **mocked ≠ live**.

## IDE ↔ Code-OSS

| IDE overlay | Upstream tag | Upstream SHA | Node | Electron pin | Заявленные артефакты |
|-------------|--------------|--------------|------|--------------|-------------------|
| post-Prompt-17 pin | `1.151.0` | `b0a88f1ae0e77a6c2f8c67a67ff4f514ab307a97` | 24.22.3 | 43.8.13 | только overlay-package; desktop installers **empty** (Prompt 18) |

IDE обновляется **независимо** от Platform. Поддерживаемая пара для этого RC: Platform `0.2.0-pilot` + extension `0.5.4` + host `1.151.0`.

## Gallery / updates

| Поверхность | Источник | Подпись |
|---------|--------|---------|
| Extensions | Open VSX или bundled allowlist | Целостность пакета через host; Marketplace **запрещён** |
| Канал обновлений IDE overlay | `preview` / `nightly` / `stable` | `stable` требует ключ манифеста Ed25519 |

## Явные несовместимости

- Клиенты/эндпоинты Microsoft VS Code Marketplace с product.json AI-HUB IDE
- Расширение `0.5.x` против hub без `/api/v1` без compatibility shim
- Общий multi-hub Postgres без remediation SF-01
