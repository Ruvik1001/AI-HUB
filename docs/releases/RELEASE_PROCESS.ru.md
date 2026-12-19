# Процесс релиза

**Русский** | [English](RELEASE_PROCESS.md)

Процесс публикует только **preview** после gates. Stable не публикуется, GitHub Releases не перезаписываются, опубликованные tags не перемещаются.

## Независимые версии

См. [COMPATIBILITY_MATRIX.ru.md](COMPATIBILITY_MATRIX.ru.md) и [HUB_IDE_CONTRACT.json](../contracts/HUB_IDE_CONTRACT.json).

| Компонент | Текущая |
|-----------|---------|
| Backend | `0.3.2-pilot` |
| IDE | `0.2.3-preview` |
| Extension | `0.6.0` |
| Local Runtime | `0.1.0` |
| Схема deployment bundle | `1` |
| Pin Code-OSS | `1.151.0` (движок хоста, не версия IDE) |
| Alembic head | `0011_user_providers` |

## Что публикуется

| Артефакт | Куда | Примечание |
|----------|------|------------|
| `aihub-api`, `aihub-worker`, `aihub-migrate`, `aihub-mcp-gateway` | GHCR и image tarball в GitHub Release | Неизменяемые теги `VERSION` и `sha-<commit>`; деплой по digest. Релиз также кладёт `aihub-*-image.tar.gz` |
| Архивы исходников | Assets GitHub Release | `aihub-source.tar.gz` и `aihub-source.zip` дерева tag |
| SBOM, checksums, release manifest | Assets GitHub Release | Повторно скачиваются и проверяются |
| Внутренние Python/uv packages | **не публикуются** | Внутренности monorepo остаются неопубликованными |
| VSIX / IDE overlay / desktop installers / исходники IDE | GitHub Release AI-HUB-IDE | Preview включает `aihub-ide-setup.exe`, `aihub-ide-setup.deb` и `aihub-ide-source.*`; unsigned, пока нет signing secrets |
| Desktop installers | Не заявлены | `desktop_installers.claimed` пуст |

## Gates

1. Tag или явный `workflow_dispatch` с `publish=true`. Обычный push в `main` не публикует.
2. Точный commit SHA, чистое дерево, проверки версий/матрицы.
3. Обязательный CI на этом SHA имеет `success`.
4. Сборка реальных deployable images, scan CRITICAL, SBOM.
5. При publish — push в GHCR, pull обратно по digest, повторный scan.
6. Создаётся **новый** GitHub prerelease. Если tag/release уже есть — отказ.
7. Повторное скачивание assets и проверка SHA-256.
8. Stable отклоняется: Hub остаётся dedicated pilot; нет signing credentials и installer smoke.
9. Публикация в Open VSX требует подтверждённой publisher authorization (сейчас нет).

## Credentials (только метаданные)

Проверено 2026-12-19: есть admin permission; Actions secrets = `0`; environments = `0`. Значения секретов не читались. Cosign / Authenticode / токены Open VSX не настроены.

## Каналы

- `preview`: допускается после gates выше; unsigned, пока нет проверенной подписи.
- `stable`: отказ, пока нет signing, claimed installers и smoke evidence.

Обновление: [UPGRADE.ru.md](UPGRADE.ru.md). Откат: [ROLLBACK.ru.md](ROLLBACK.ru.md). Ограничения: [KNOWN_LIMITATIONS.ru.md](KNOWN_LIMITATIONS.ru.md).
