# Безопасность

## Основные угрозы и контроли

| Область | Контроль |
|------|---------|
| Секреты в git / чате | `.gitignore`, SecretStorage / `secrets.env`, redaction |
| Утечки между хабами | Hub-scoped запросы + Postgres RLS |
| Злоупотребление SSH | Allowlist (не-owner), structured ops, free-form off, approvals, known_hosts |
| Утечка локального кода | Allowlist путей bridge, режимы upload |
| Supply chain | CI: ruff, pytest, gitleaks, pip-audit |

## Operator Mode

Аутентифицированное повышение с TTL и audit. Не отключает изоляцию и redaction. **Owner** в Operator Mode может ходить на любой хост; остальные — только `SSH_ALLOWLIST`.

## Сообщения об уязвимостях

Private advisory или контакт maintainers — без публичных деталей эксплойта.
