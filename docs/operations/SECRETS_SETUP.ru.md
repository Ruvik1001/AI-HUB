# Настройка секретов

**Русский** | [English](SECRETS_SETUP.md)

Шаблоны: `instances/_template/secrets.env.example`, `deploy/.env.example`. Реальные файлы остаются в gitignore.

## Обязательные ключи

- `POSTGRES_PASSWORD`
- `JWT_SECRET`
- `AIHUB_MCP_GATEWAY_TOKEN`
- `INTERNAL_BOT_SECRET`, если включён профиль bot
- Ключи провайдеров только если нужен живой LLM (`LLM_MOCK=0`)

## Генерация

```bash
python deploy/scripts/generate_secrets.py --instance myhub --dry-run
python deploy/scripts/generate_secrets.py --instance myhub
```

Скрипт пишет `instances/myhub/secrets.env` и не печатает значения.

## Правила оператора

- Вводить секреты через SSH-сессию, хранилище ОС или secret manager. Не вставлять их в чат.
- Учётка деплоя — least privilege.
- Ротация: новые значения на сервере, рестарт сервисов, отзыв старых ключей провайдера.
- Ключ шифрования backup (`AIHUB_BACKUP_KEY`) хранить в offline escrow, не рядом с dump.
- Diagnostic bundle редактирует Authorization и secret-like присваивания.
