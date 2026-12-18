# Deployment topology

| Profile | File | Notes |
|---------|------|-------|
| Local dev | `docker-compose.yml` | api + pg + redis; optional full |
| Minimal / single-node prod | `docker-compose.prod.yml` | migrate + api + worker `all` |
| Scale-out workers | `docker-compose.scale.yml` | role-split pools |
| Remote workers | `docker-compose.workers-remote.yml` | external PG/Redis |
| External infra overlay | `docker-compose.external-infra.yml` | |

Each service: own container command, healthcheck where applicable, restart policy, resource limits in prod/scale files.

**API multi-replica:** supported architecturally (stateless); requires sticky-session avoidance and shared Redis for rate limits. Drill **NOT RUN** here.

Russian: [DEPLOYMENT_TOPOLOGY.ru.md](DEPLOYMENT_TOPOLOGY.ru.md).
