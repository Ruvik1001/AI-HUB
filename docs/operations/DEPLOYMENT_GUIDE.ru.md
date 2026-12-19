# Руководство по развёртыванию

**Русский** | [English](DEPLOYMENT_GUIDE.md)

Этот комплект использует уже существующие профили Docker Compose. Kubernetes, Helm и второй стек не добавляются. Backend остаётся **dedicated pilot**, не production GA.

## Модель цели

| Пункт | Сейчас поддерживается |
|------|----------------|
| Способ установки | Docker Compose на одном хосте (`deploy/docker/docker-compose.prod.yml`) |
| Разнесённые воркеры | `docker-compose.scale.yml` / `workers-remote.yml` |
| ОС / arch | Linux x86_64 с Docker Engine + Compose v2. Windows/macOS — только локальный smoke |
| Минимум ресурсов | стартовая оценка 4 vCPU / 8 GB RAM / 40 GB диск; нагрузка не измерена |
| Рекомендуемо | 8 vCPU / 16 GB RAM / 100 GB диск |
| Порты | API `8100`, опционально web `3100`. Postgres, Redis, MCP gateway и Local Runtime наружу не публиковать |
| TLS / DNS | TLS на reverse proxy перед API/web. HTTP только для доверенного локального smoke |
| Данные | PostgreSQL 16, Redis 7 AOF, тома `aihub_pgdata`, `aihub_redis`, `aihub_hub_files`, `aihub_voice_models` |
| Секреты | `instances/<id>/secrets.env` (gitignore). В образы не вшивать |
| Health | `/livez` — liveness; production `/readyz` требует БД + Redis + heartbeat воркера |
| Обновления | digest или неизменяемый tag. Backup, одна миграция, ожидание `/readyz` |
| HA | Не реализовано |

Сервисы: postgres, redis, migrate (one-shot), mcp-gateway, api, worker. Опциональные профили: `web`, `bot`.

Production-образ API по умолчанию включает voice extra (`AIHUB_WITH_VOICE=1`). PyAV закреплён на `14.2.0` с manylinux wheels: у `14.4.0` сейчас только sdist, и сборка на Debian 12 с FFmpeg 5 не проходит.

Сеть: публиковать можно API и web; БД и Redis остаются во внутренней сети Compose. Firewall: 80/443 на proxy и SSH только из сети оператора.

## Команды (с этого ПК, после отдельной авторизованной серверной сессии)

```bash
./deploy/scripts/preflight.sh --instance myhub --dry-run
./deploy/scripts/plan.sh --instance myhub --dry-run
# в instances/myhub/hub.yaml задайте hub_id = myhub до install
python deploy/scripts/generate_secrets.py --instance myhub
./deploy/scripts/install.sh --instance myhub --dry-run
./deploy/scripts/install.sh --instance myhub
./deploy/scripts/healthcheck.sh --instance myhub
./deploy/scripts/diagnostic_bundle.sh --instance myhub
```

Production install на этом промпте не запускать. Prompt 09 — отдельный авторизованный шаг.

## Позже понадобятся credentials (не вставлять в чат)

- SSH host, пользователь и ключ или agent — хранилище ОС / SSH agent
- Учётка деплоя с правами Docker, по возможности без root login
- DNS/TLS, если proxy ещё не настроен
- Ключи провайдеров в `secrets.env` на сервере, не в Git и не в чат
- Место escrow для dump и ключа backup

См. [SERVER_PREFLIGHT.ru.md](SERVER_PREFLIGHT.ru.md), [SECRETS_SETUP.ru.md](SECRETS_SETUP.ru.md), [BACKUP_RESTORE.ru.md](BACKUP_RESTORE.ru.md), [ROLLBACK.ru.md](ROLLBACK.ru.md), [ACCEPTANCE_TEST_PLAN.ru.md](ACCEPTANCE_TEST_PLAN.ru.md), [TROUBLESHOOTING.ru.md](TROUBLESHOOTING.ru.md).
