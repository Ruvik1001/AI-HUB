# Runbook: Provider rate limit

**Alert:** `provider_rate_limited`  
**Symptoms:** `aihub_provider_rate_limits_total` rising; chat/jobs retry with 429.

## Triage

1. Identify `provider` label (never tenant ids on metrics).
2. Confirm retries are bounded (`next_run_at` / dead_letter).
3. Check cost/token rollup for unexpected flood.

## Mitigate

- Reduce concurrency / model tier for non-critical traffic.
- Spread load across providers if configured.
- If single tenant flooding — use task tenant concurrency limits (jobs recovery doc).
