# Topology and sizing

## Profiles (Prompt 15 names)

| Profile | Compose | HA claim |
|---------|---------|----------|
| **single-host** | `docker-compose.prod.yml` | Not HA — one node |
| **split-workers** | `docker-compose.scale.yml` and/or `docker-compose.workers-remote.yml` | Workers on other hosts; not multi-AZ HA |
| **high-availability** | — | **Not implemented** — do not market |
| Kubernetes/Helm | — | **Not shipped** (see DEPLOYMENT.md) |

External PG/Redis: overlay `docker-compose.external-infra.yml` + `EXTERNAL_*` URLs (TLS via `ssl=require` / `rediss://`).

## Reference diagrams

See [ARCHITECTURE_TARGET.md](ARCHITECTURE_TARGET.md) Mermaid. C4: [C4-containers.md](C4-containers.md).

## Sizing (honest)

Load/chaos measurements from Prompt 13 remain **NOT RUN** for published RPS. Starting guidance for a **small team** (unmeasured — revise after hey/k6):

| Component | Starting point | Scale next |
|-----------|----------------|------------|
| API | 1× 2 CPU / 2 GB | Horizontal replicas behind LB when pool/CPU saturates |
| Worker `all` | 1× 2 CPU / 2 GB | Split roles before adding API shards |
| Artifact | 1× 4 CPU / 4 GB | Horizontal artifact workers |
| Postgres | managed / 2–4 GB | Dedicated hub DB; connection pool |
| Redis | 256 MB–1 GB | AOF on; don't share across hubs |

Fill measured p95/RPS in [PERFORMANCE_BASELINE.md](../engineering/PERFORMANCE_BASELINE.md) after real runs.
