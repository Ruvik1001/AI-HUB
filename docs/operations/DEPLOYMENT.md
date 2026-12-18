# Deployment profiles

## Profiles

| Profile | Compose file | Audience |
|---------|--------------|----------|
| Local development | `deploy/docker/docker-compose.yml` | Contributors (`LLM_MOCK=1`, auto-migrate) |
| Single-node production | `deploy/docker/docker-compose.prod.yml` | Self-hosted teams |
| Multi-container scale | `deploy/docker/docker-compose.scale.yml` | Same site, split workers by role |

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

## Health

| Endpoint | Use |
|----------|-----|
| `GET /livez` | Liveness (no deps) |
| `GET /readyz` | Readiness (DB required) |
| `GET /health` | Operator snapshot |

Workers: Redis key `aihub:worker:heartbeat` + graceful drain on SIGTERM (`AIHUB_WORKER_DRAIN_SEC`).

## Configuration

- `instances/<id>/hub.yaml` — hub config
- `instances/<id>/secrets.env` — secrets (gitignored)
- `deploy/.env.example` — compose variables (fictional sample only)
