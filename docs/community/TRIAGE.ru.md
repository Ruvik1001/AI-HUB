# Workflow triage Issues

## Labels (рекомендуемые)

| Label | Use |
|-------|-----|
| `bug` / `enhancement` / `docs` | Стандарт |
| `good first issue` | **Только** если maintainer проверил: задача реальна, scoped, с менторством |
| `help wanted` | Одобренный внешний вклад |
| `security` | Не для публичных exploit detail — Advisories |
| `needs-repro` / `blocked` / `wontfix` / `duplicate` | Статусы |
| `area:*` | Ownership → [MAINTAINERS.md](../../MAINTAINERS.md) |
| `status:beta` / `status:experimental` | Non-GA — features.md |

## Triage

1. Сначала Security Advisories.
2. `needs-repro` >14 дней → ping, затем close.
3. Не ставить `good first issue` на спекулятивные задачи.
4. Изменения contract JSON — связывать оба репозитория.

English: [TRIAGE.md](TRIAGE.md).
