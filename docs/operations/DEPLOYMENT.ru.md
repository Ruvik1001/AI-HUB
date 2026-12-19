# Профили развёртывания

## Профили

| Профиль (Prompt 15) | Файл Compose | Аудитория |
|---------------------|--------------|----------|
| Локальная разработка | `deploy/docker/docker-compose.yml` | Контрибьюторы (`LLM_MOCK=1`, auto-migrate) |
| **single-host** | `deploy/docker/docker-compose.prod.yml` | Минимальный supported self-hosted prod |
| **split-workers** | `scale.yml` + `workers-remote.yml` | Воркеры на отдельных хостах |
| External PG/Redis | overlay `external-infra.yml` | Управляемые БД/кэш с TLS |
| **high-availability** / Helm | — | **Не реализовано** — не заявлять |

### Почему пока не Helm / Kubernetes

Критерии из дорожной карты ADR по архитектуре **не** выполнены для полноценного chart:

- Один team владеет hub; нет cadence релизов в нескольких кластерах
- Разделение процессов уже доступно через Compose + `AIHUB_WORKER_ROLE`
- Преждевременный Helm добавляет долг по values-schema / CRD без измеренной потребности

Пересмотреть, когда появятся владение multi-cluster ops или независимые SLO автомасштабирования.

## Чистая установка на одном узле

```bash
# 1. Клон репозитория (или распаковка артефактов релиза с тем же commit)
cp -r instances/_template instances/myhub
# в instances/myhub/hub.yaml hub_id должен совпадать с myhub / HUB_ID
cp instances/myhub/secrets.env.example instances/myhub/secrets.env
# отредактировать secrets.env — задать POSTGRES_PASSWORD, JWT_SECRET, ключи провайдеров
cp deploy/.env.example deploy/.env
# POSTGRES_PASSWORD должен совпадать с secrets.env

export HUB_INSTANCE=myhub HUB_ID=myhub
export POSTGRES_PASSWORD="$(grep ^POSTGRES_PASSWORD= instances/myhub/secrets.env | cut -d= -f2-)"

docker compose -f deploy/docker/docker-compose.prod.yml --env-file deploy/.env \
  -p aihub-myhub up -d --build

# migrate выполняется как one-shot сервис до API (AIHUB_AUTO_MIGRATE=0 на API)
./deploy/scripts/healthcheck.sh --instance myhub
# API_URL=http://localhost:8100/readyz ./deploy/scripts/healthcheck.sh
```

Опционально web UI: добавить `--profile web`. Бот: `--profile bot`.

## Образы процессов

Собираются из одного commit исходников + `uv.lock`:

| Процесс | Target Dockerfile | Примечания |
|---------|-------------------|-------|
| API | `Dockerfile.runtime` → `api` | non-root uid 10001 |
| Worker | `worker` | `AIHUB_WORKER_ROLE` |
| Artifact | `artifact` | LibreOffice |
| Bot | `bot` | |
| Migrate | `migrate` | one-shot |

В dev также остаются алиасы `Dockerfile.api` / `.worker` / `.bot`.

## Настройки безопасности по умолчанию (prod)

- Non-root `user: "10001:10001"`
- `read_only: true` + явные монтирования `/data` + tmpfs `/tmp`
- `cap_drop: ALL`, `no-new-privileges`
- Секреты только через `env_file` / внешнее хранилище секретов — **никогда** в слоях образа
- Лимиты ресурсов через Compose `deploy.resources` (учитываются в Swarm; рекомендательные в Compose)

## Health

| Endpoint | Назначение |
|----------|-----|
| `GET /livez` | Liveness (без зависимостей) |
| `GET /readyz` | Readiness (всегда БД; в production также Redis + heartbeat воркера) |
| `GET /health` | Снимок для оператора |

Воркеры: ключ Redis `aihub:worker:heartbeat` + плавный drain при SIGTERM (`AIHUB_WORKER_DRAIN_SEC`).

## Конфигурация

- `instances/<id>/hub.yaml` — конфиг hub
- `instances/<id>/secrets.env` — секреты (в .gitignore)
- `deploy/.env.example` — переменные compose (только вымышленный пример)