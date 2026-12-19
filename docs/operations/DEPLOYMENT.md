# Deployment profiles

## Profiles

| Profile (Prompt 15) | Compose file | Audience |
|---------------------|--------------|----------|
| Local development | `deploy/docker/docker-compose.yml` | Contributors (`LLM_MOCK=1`, auto-migrate) |
| **single-host** | `deploy/docker/docker-compose.prod.yml` | Smallest supported self-hosted production |
| **split-workers** | `docker-compose.scale.yml` + optional `workers-remote.yml` | API/DB/Redis on infra; workers on dedicated hosts/groups |
| External PG/Redis | overlay `docker-compose.external-infra.yml` | Managed Postgres/Redis with TLS URLs |
| **high-availability** | — | **Not implemented / not tested** — do not label HA |
| Kubernetes / Helm | — | **Not shipped**; not required for normal use |

Architecture: [ARCHITECTURE_TARGET.md](../architecture/ARCHITECTURE_TARGET.md), [TOPOLOGY_AND_SIZING.md](../architecture/TOPOLOGY_AND_SIZING.md).

### Why not Helm / Kubernetes (yet)

Criteria from architecture ADR extraction roadmap are **not** met for a first-class chart:

- One team owns the hub; no multi-cluster release cadence
- Process split is already available via Compose + `AIHUB_WORKER_ROLE`
- Premature Helm adds values-schema / CRD debt without measured need

Revisit when multi-cluster ops ownership or independent autoscaling SLOs require it.

## Clean single-node install

```bash
# 1. Clone repo (or unpack release artifacts with the same commit)
cp -r instances/_template instances/myhub
# edit instances/myhub/hub.yaml so hub_id matches myhub / HUB_ID
cp instances/myhub/secrets.env.example instances/myhub/secrets.env
# edit secrets.env — set POSTGRES_PASSWORD, JWT_SECRET, provider keys
cp deploy/.env.example deploy/.env
# set POSTGRES_PASSWORD to match secrets.env

export HUB_INSTANCE=myhub HUB_ID=myhub
export POSTGRES_PASSWORD="$(grep ^POSTGRES_PASSWORD= instances/myhub/secrets.env | cut -d= -f2-)"

docker compose -f deploy/docker/docker-compose.prod.yml --env-file deploy/.env \
  -p aihub-myhub up -d --build

# migrate runs as a one-shot service before API (AIHUB_AUTO_MIGRATE=0 on API)
./deploy/scripts/healthcheck.sh --instance myhub
# API_URL=http://localhost:8100/readyz ./deploy/scripts/healthcheck.sh
```

Optional web UI: add `--profile web`. Bot: `--profile bot`.

## Process images

Built from one source commit + `uv.lock`:

| Process | Dockerfile target | Notes |
|---------|-------------------|-------|
| API | `Dockerfile.runtime` → `api` | non-root uid 10001 |
| Worker | `worker` | `AIHUB_WORKER_ROLE` |
| Artifact | `artifact` | LibreOffice |
| Bot | `bot` | |
| Migrate | `migrate` | one-shot |

Dev also keeps `Dockerfile.api` / `.worker` / `.bot` aliases.

## Security defaults (prod)

- Non-root `user: "10001:10001"`
- `read_only: true` + explicit `/data` mounts + `/tmp` tmpfs
- `cap_drop: ALL`, `no-new-privileges`
- Secrets only via `env_file` / external secret store — **never** in image layers
- Resource limits via Compose `deploy.resources` (honoured on Swarm; advisory on Compose)
- **No** `/var/run/docker.sock` on API; coding sandbox socket is opt-in on `worker-coding` only

## Split workers onto another host

```bash
# On worker host — pin digests from release metadata
export AIHUB_IMAGE_WORKER=ghcr.io/org/aihub-runtime@sha256:...
export EXTERNAL_REDIS_URL=redis://infra-host:6379/0
export EXTERNAL_DATABASE_URL_APP=postgresql+asyncpg://aihub_app:...@infra-host:5432/aihub
docker compose -f deploy/docker/docker-compose.workers-remote.yml \
  --env-file deploy/.env -p aihub-workers up -d
```

## Backup / restore / rollback

- Backup: `deploy/scripts/backup.sh`
- Restore: `deploy/scripts/restore.sh` + [DISASTER_RECOVERY.md](DISASTER_RECOVERY.md)
- Upgrade/rollback: [UPGRADE_AND_ROLLBACK.md](UPGRADE_AND_ROLLBACK.md)
- Migrations: [MIGRATIONS.md](MIGRATIONS.md) (`AIHUB_AUTO_MIGRATE=0`, advisory lock)

## Health

| Endpoint | Use |
|----------|-----|
| `GET /livez` | Liveness (no deps) |
| `GET /readyz` | Readiness (DB always; production also Redis + worker heartbeat) |
| `GET /health` | Operator snapshot |

Workers: Redis key `aihub:worker:heartbeat` + graceful drain on SIGTERM (`AIHUB_WORKER_DRAIN_SEC`).

## Configuration

- `instances/<id>/hub.yaml` — hub config
- `instances/<id>/secrets.env` — secrets (gitignored)
- `deploy/.env.example` — compose variables (fictional sample only)
