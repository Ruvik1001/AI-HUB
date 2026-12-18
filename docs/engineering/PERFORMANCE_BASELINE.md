# Performance baseline

**Status:** measurements **not** published as product claims.  
Record real numbers here only after running the commands below on a named machine.

| Scenario | Method | Result | Date / host |
|----------|--------|--------|-------------|
| API `/health` latency | `curl -w '%{time_total}\n' -o /dev/null -s http://localhost:8000/health` | *not measured this session* | — |
| Chat sync (LLM_MOCK) | pytest timing / manual | unit suite only | — |
| Concurrent chats | *no load harness in repo yet* | — | — |
| Model/tool cost | UsageLedger + budgets | enforced; no public $/1k claim | — |
| Large context | *not benchmarked* | — | — |
| Worker saturation | *not benchmarked* | — | — |

## Rules for public posts

- Do **not** invent p95 latency, RPS, or “X% cheaper than ChatGPT” figures  
- If a number appears in Habr/Dev.to/Reddit drafts, it must have a row in this table with command + host  
- Prefer linking to pytest and health checks over microbenchmark theater  

## Suggested harness (future)

1. `hey` or `k6` against `/health` and authenticated `/api/v1/chat` with `LLM_MOCK=1`  
2. ARQ queue depth under N concurrent `run_task`  
3. Budget ledger rows per simulated day  

Until those exist, say: **“performance baselines are tracked in-repo and not yet published.”**
