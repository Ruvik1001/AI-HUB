# Обновление и откат

## Обновление (один узел)

1. **Бэкап** БД + офлайн-копия `secrets.env` / `hub.yaml`:
   ```bash
   COMPOSE_FILE=deploy/docker/docker-compose.prod.yml \
     ./deploy/scripts/backup.sh myhub ./backups
   ```
2. **Pull** **тех же digests**, продвинутых со staging (не пересобирать иначе для prod).
3. **Migrate один раз** (сервис Compose `migrate` или `./deploy/scripts/migrate.sh`).
4. **Прокатить** API/воркеры/web на новые образы; дождаться `/readyz`.
5. Записать `DEPLOYMENT_VERSION` и digests образов в тикет изменения.

```bash
export HUB_INSTANCE=myhub POSTGRES_PASSWORD=…
docker compose -f deploy/docker/docker-compose.prod.yml -p aihub-myhub pull   # при registry
docker compose -f deploy/docker/docker-compose.prod.yml -p aihub-myhub up -d
```

## Откат — контейнеры vs схема

| Тип | Действие | Влияние на данные |
|------|--------|-------------|
| **Откат контейнеров** | Переразвернуть предыдущие **digests** образов | Нет, если схема совместима |
| **Откат схемы** | Восстановить БД из дампа до обновления | Потеря записей после бэкапа |
| **Откат конфига** | Восстановить прежний `hub.yaml` / secrets | Без изменения БД |

**Никогда** не предполагайте, что `alembic downgrade` безопасен для production. Предпочитайте expand/contract (см. `MIGRATIONS.ru.md`), чтобы откат контейнеров работал без downgrade схемы.

### Откат только контейнеров

```bash
# Закрепить предыдущие digests в env, затем:
docker compose -f deploy/docker/docker-compose.prod.yml -p aihub-myhub up -d
```

### Откат схемы/данных

```bash
CONFIRM=YES COMPOSE_PROJECT=aihub-myhub \
  ./deploy/scripts/restore.sh ./backups/aihub-myhub-<stamp>.sql.gz
# Затем запустить прежние digests контейнеров
```

## Совместимость

См. [COMPATIBILITY_MATRIX.ru.md](COMPATIBILITY_MATRIX.ru.md). API `N` должен работать со схемой от migrate job релиза `N` (или expand-совместимой `N-1` в окнах dual-write).

## Tenancy / RLS (миграции 0008–0009)

После upgrade схемы: migrate на admin DSN → `ensure_app_db_role.sh` → `DATABASE_URL=aihub_app` → `HUB_MODE=dedicated` → `diagnose_db_tenancy.py` (`ok: true`). Downgrade RLS в fail-open **не** поддерживается — откат схемы только из backup.