# Контрольный список релиза

## До cut

- [ ] Обновлён `CHANGELOG.md`; ссылки на заметки по миграциям
- [ ] Проверена строка матрицы совместимости
- [ ] CI на commit релиза зелёный (lint, unit, integration, contract, gitleaks, pip-audit)
- [ ] Architecture check `scripts/check_architecture.py` зелёный
- [ ] Сборка контейнеров (api/worker/migrate) + Trivy / SBOM к RC
- [ ] Деплой на staging **кандидатских digests**
- [ ] Smoke на staging: `/livez`, `/readyz`, вход, один чат, одна задача
- [ ] Бэкап на staging и prod до promote
- [ ] Restore drill в CI или staging (`deploy/scripts/restore_drill.sh`)

## Promote

- [ ] Записать digests в JSON метаданных релиза
- [ ] Один migrate job на prod
- [ ] Прокатить контейнеры prod на **те же** digests
- [ ] Health gate 15m
- [ ] Тег git `vX.Y.Z` при стабильности

## Честность — gates не полностью проверены в этой среде

Зафиксировать в release notes, если что-то пропущено:

| Gate | Статус в CI по умолчанию |
|------|----------------------|
| Полный soak multi-node scale | **Не в CI** — вручную / staging |
| Cosign keyless signature | **Опционально** — workflow может пропустить без OIDC push в registry |
| Чистая установка из GHCR pull (без локальной сборки) | **Release workflow** при наличии учётных данных registry |
| Visual QA LibreOffice artifact в prod-образе | Собрано в target `artifact`; полный QA нужны staging data |

## После релиза

- [ ] Контрольные суммы артефактов бэкапа хранить офлайн
- [ ] Открыть follow-up по пропущенным gates