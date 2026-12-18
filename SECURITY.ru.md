# Политика безопасности

## Поддерживаемые версии

| Версия | Поддерживается |
|---------|-----------|
| `main` / `0.2.x-pilot` | Да — активная разработка |
| Старые теги / forks | Только best-effort |

Этот проект — **self-hosted pilot**, не certified cloud SaaS. **Не заявляются** сертификаты SOC2 / ISO / pen-test.

## Сообщение об уязвимости

**Не** открывайте публичный GitHub Issue с деталями эксплойта.

1. Предпочтительно **GitHub Security Advisories** (Private vulnerability reporting) в этом репозитории, если включено.
2. Иначе email maintainers из [docs/engineering/RELEASE.md](docs/engineering/RELEASE.md) с:
   - затронутый компонент / версия / commit SHA, если известен
   - шаги воспроизведения (минимальные)
   - impact (auth bypass, cross-hub read, RCE, secret leak и т.д.)
   - известен ли уже fix

Цель — подтвердить в течение **7 дней** и дать план remediation после валидации. Сроки disclosure согласуются с репортёром.

## Highlights scope

Примеры in scope:

- Cross-hub / cross-user data exposure
- Authn/authz bypass, проблемы JWT/session
- Утечка secrets через logs, prompts, tool traces, artifacts или APIs
- Небезопасные пути tool / MCP / SSH / local-bridge execution
- Supply-chain issues в публикуемых release artifacts

Примеры out of scope:

- Denial of service против self-hosted instance под вашим контролем
- Проблемы, требующие уже скомпрометированных host secrets (`secrets.env`)
- Уязвимости только у сторонних model providers

## Документация по безопасности

- Threat model и controls: [docs/security.ru.md](docs/security.ru.md)
- Privacy / data flow: [docs/privacy.ru.md](docs/privacy.ru.md)
- Feature honesty (что *не* GA): [docs/features.ru.md](docs/features.ru.md)
- Известные engineering risks: [docs/engineering/TECHNICAL_DEBT.md](docs/engineering/TECHNICAL_DEBT.md)