# Chaos / failure catalog (Prompt 13)

Status values: **PASS** | **FAIL** | **NOT RUN**. Unrun tests stay **NOT RUN** — never claim PASS.

| ID | Scenario | Inject | Expect | Recovery check | Status |
|----|----------|--------|--------|----------------|--------|
| C-01 | API process restart | kill API PID / docker restart api | in-flight requests may 502; new `/livez` after boot | `/startup` then `/readyz` 200; no orphan leases forever | **NOT RUN** |
| C-02 | Worker kill mid-job | kill worker while task RUNNING | lease expires; reconciliation reclaim | task not stuck forever; no duplicate side effect for non-idempotent | **NOT RUN** |
| C-03 | Redis restart | restart Redis | queue soft-dep; API stays live | `/livez` ok; `/readyz` reports redis; jobs resume | **NOT RUN** |
| C-04 | DB connection loss | block Postgres / revoke connections | `/readyz` 503; `/livez` still 200 | reconnect after restore; no silent OK | **NOT RUN** |
| C-05 | Provider timeout | force LLM timeout / mock delay | chat soft-fail with correlation; budget not double-charge | retry policy; `provider_rate_limits` if 429 | **NOT RUN** |
| C-06 | Provider rate limit | inject 429 | `aihub_provider_rate_limits_total` increments; user-visible budget/error | circuit / backoff | **NOT RUN** |
| C-07 | MCP server crash | kill MCP stdio/http child | invoke fail with correlation; health gauge 0 | server recover → invoke ok; no grant bypass | **NOT RUN** |
| C-08 | Artifact worker OOM/timeout | cgroup kill / long render | outcome=fail metric; no fake visual_qa ready | retry bounded; package not marked ok | **NOT RUN** |
| C-09 | Object storage outage | block S3/MinIO | upload/download fail closed | restore; no silent success | **NOT RUN** |
| C-10 | Network partition | iptables / compose disconnect API↔worker | queue ages; heartbeats miss | heal partition; no duplicated outbox side effects | **NOT RUN** |

## Validation rules

1. Record host, commit SHA, compose profile, duration.
2. Confirm **no lost** durable tasks (reconcile) and **no duplicated** non-idempotent side effects.
3. Attach `/api/v1/observability/snapshot` before/after.
4. If not executed in this environment → leave **NOT RUN**.

## Local dry checklist

```bash
python scripts/chaos/print_status.py
```
