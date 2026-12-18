# Резервное копирование и восстановление

## Что резервируется

| Ресурс | Инструмент | Примечания |
|-------|------|-------|
| PostgreSQL | `deploy/scripts/backup.sh` → `pg_dump \| gzip` | Контрольная сумма в `.meta.json` |
| Опциональный шифротекст | Fernet через `AIHUB_BACKUP_KEY` / passphrase | `.sql.gz.enc` |
| Секреты / hub.yaml | **Офлайн**-копия | Не входят в дамп |
| Object / том hub-files | Снимок тома или `tar` | На стороне оператора |
| Версия схемы | Alembic head в дампе + meta `app_version_hint` | |

## Команды

```bash
# Резервная копия (prod compose)
COMPOSE_FILE=deploy/docker/docker-compose.prod.yml \
  ./deploy/scripts/backup.sh myhub ./backups

# Шифрование
export AIHUB_BACKUP_KEY="$(python -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())')"
./deploy/scripts/backup.sh myhub ./backups

# Восстановление (разрушительно — CONFIRM=YES)
CONFIRM=YES COMPOSE_PROJECT=aihub-myhub \
  ./deploy/scripts/restore.sh ./backups/aihub-myhub-….sql.gz

# Изолированная проверка (CI / staging)
./deploy/scripts/restore_drill.sh [optional-dump.sql.gz]
```

## Хранение

`AIHUB_BACKUP_RETENTION_DAYS` (по умолчанию 14) — `backup.sh` удаляет более старые файлы дампов. Храните как минимум одну офлайн/WORM-копию вне каталога с ротацией.

## Контрольный список проверки

1. `sha256` в `.meta.json` совпадает с файлом.
2. Расшифровка (если зашифровано) тем же ключом; контрольная сумма открытого файла совпадает с meta.
3. Восстановление в **изолированный** compose-проект.
4. `SELECT 1` + текущая ревизия Alembic + smoke `/readyz`.
5. Выборочная проверка одной строки арендатора для тестового hub.

## RPO / RTO (измеренные)

**Не** считайте их договорными SLA, пока не измерите на своём оборудовании.

| Метрика | Эта среда | Примечания |
|--------|------------------|-------|
| RPO | Интервал резервного копирования задаёт оператор | Скрипт не делает непрерывную репликацию |
| RTO (restore_drill, пустая БД) | Измеряется в CI compose job при доступном Docker | Локальный хост Windows в этом проходе hardening: движок Docker **недоступен** — drill **НЕ ЗАПУСКАЛСЯ** здесь |
| RTO (полные hub files + секреты) | Не измерялось | Зависит от object store и получения секретов |

См. также [DISASTER_RECOVERY.ru.md](DISASTER_RECOVERY.ru.md), [UPGRADE_AND_ROLLBACK.ru.md](UPGRADE_AND_ROLLBACK.ru.md).