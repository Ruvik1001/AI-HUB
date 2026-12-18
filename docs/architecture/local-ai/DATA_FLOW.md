# Local AI — data flows

## Scenario A — IDE local inference

```text
User → IDE Chat UI
     → Extension (policy: allow_local?)
     → loopback HTTPS/HTTP + device token → Local Runtime
     → Task Router → Residency → Adapter → model
     → tokens → Extension → UI
Optional: Extension POST /api/v1/usage/local-summary (no prompt body)
```

**No** Hub LLM provider keys on the device.  
**No** Extension Host loads GGUF/weights.

## Scenario B — Hub agent → device

```text
Agent/API → ModelRouter (needs local / privacy / cost)
         → Job Service create device.inference.* (PG durable)
         → Device Gateway holds lease until Runtime polls
Runtime  → outbound GET /api/v1/devices/jobs/claim (Bearer device creds)
         → runs completion
         → POST result / heartbeat
Job      → COMPLETED → Agent continues
```

### Auth artifacts

| Artifact | Where | Purpose |
|----------|-------|---------|
| User JWT | IDE SecretStorage | Hub API |
| Device pairing code | Short-lived Hub-issued | Bind device to user+hub |
| Device refresh/access | Runtime secure store (OS keychain) | Outbound Gateway |
| Loopback token | Runtime ↔ Extension | Local only |

### Cancellation / retry

- Hub cancel sets job `cancel_requested` (existing task pattern).  
- Runtime heartbeats lease; expiry → Job Service recovery → reassign or fail.  
- At-least-once delivery; idempotency key on result POST.

## Non-flows (forbidden)

- Public `0.0.0.0` inference bind  
- Port-forward / inbound Hub→NAT  
- API process spawning llama.cpp  
- Extension Host loading models  

Russian: [DATA_FLOW.ru.md](DATA_FLOW.ru.md).
