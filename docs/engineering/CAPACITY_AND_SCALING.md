# Capacity and scaling model

| Field | Value |
|-------|--------|
| Status | **Model + knobs** — measured 1000 VU load **NOT RUN** on audit host |
| Related | [../operations/CAPACITY_AND_LOAD.md](../operations/CAPACITY_AND_LOAD.md), [../architecture/TOPOLOGY_AND_SIZING.md](../architecture/TOPOLOGY_AND_SIZING.md) |

## Do not conflate metrics

| Metric | Meaning |
|--------|---------|
| Registered users | Rows in users table — cheap |
| MAU / DAU | Product analytics — not enforced |
| Concurrent WebSocket/API sessions | Connection + memory on API |
| Concurrent agent/LLM jobs | LLM $ + worker CPU + provider RPM |
| Background queue depth | Redis + PG queued tasks |

**1000 registered users ≠ 1000 simultaneous heavy agent runs.**

## Starter vs scale

| Profile | Intent | Compose |
|---------|--------|---------|
| Starter / small team | ~5 active operators (docs) | `docker-compose.prod.yml` single worker `all` |
| Large org (target) | 1000+ accounts / one Hub | Scale API + role workers; raise concurrency envs |
| Multi-tenant SaaS | Many hubs/DB | **Unsupported** without separate isolation program |

## Configurable knobs (not hidden ceilings)

| Env | Default | Raises for larger Hub |
|-----|---------|------------------------|
| `AIHUB_TASK_TENANT_CONCURRENCY` | 5 | ↑ per-hub running jobs |
| `AIHUB_TASK_GLOBAL_CONCURRENCY` | 50 | ↑ cluster running jobs |
| Budget `max_concurrent_per_user` | 4 | Policy / tariff |
| SQLAlchemy pool | defaults | Tune with PgBouncer for many API replicas |
| MCP `max_sessions` | 32 / process | More API replicas or Stage C MCP service |

## Horizontal strategy

1. Stateless API N≥2 behind LB  
2. Split worker roles (`docker-compose.scale.yml`)  
3. Scheduler 1–2 replicas  
4. Dedicated coding/artifact hosts for heavy CPU  
5. Redis/Postgres sized for connections = APIs×pool + workers  

## When to consider K8s / read replicas / DB split

Only after Compose multi-node + measured saturation (CPU, DB connections, queue wait). **K8s not required** for self-hosted pilot.

## LLM providers

External RPM/TPM and cost dominate AI scale — document per provider; Hub rate limits are safety, not SLA.

Russian: [CAPACITY_AND_SCALING.ru.md](CAPACITY_AND_SCALING.ru.md).
