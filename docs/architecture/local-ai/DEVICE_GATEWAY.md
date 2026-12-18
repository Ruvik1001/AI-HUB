# Client Device Gateway (Stage 8)

Hub-side component (`ai_hub_agents.device_gateway` + `/api/v1/devices/*`).  
Local Runtime initiates **outbound** HTTPS only (ADR-003). No inbound internet ports for inference.

## Registration

- `POST /api/v1/devices/pair/start` (user JWT) → short-lived pairing code  
- `POST /api/v1/devices/pair/complete` (code) → `device_id` + device token  
- List / revoke / rotate / disable / policy under `/api/v1/devices/...`  
- Default **`participate_in_server_tasks=false`** — no silent use of the PC for Hub jobs  
- Allowed projects must be configured; empty allowlist denies server work  

## Outbound channel

- Runtime: `POST .../runtime/heartbeat`, `.../jobs/claim`, lease accept/reject/heartbeat/result  
- Device Bearer / `X-Device-Token`  
- Nonce replay protection, rate limits, fencing tokens, result idempotency keys  
- Cross-user assign forbidden: jobs scoped to the device owner  

## Assignment protocol

1. Hub enqueues `device.inference.*` (handler `device.inference.chat`)  
2. Gateway selects eligible device (policy + load)  
3. Runtime claims → accept → runs **inference only**  
4. Result POST → Hub validates → task completes or requeues on lease expiry  

Payload is sanitized: no cloud API keys; `tools_forbidden` / `shell_forbidden`. Tool/shell execution stays on Hub authorization paths — not because the model emitted a call on the device.

## Failure modes covered in tests

Offline, lease expiry, cancel, revoke, stale credentials, stale runtime version, user-busy CPU, replay nonce, duplicate results, multi-device competition.

## VS Code bridge

Existing `/api/v1/devices/jobs/poll` + `local_*` tools unchanged (IDE FS bridge). Runtime inference uses `/jobs/claim` + lease APIs.

Russian: [DEVICE_GATEWAY.ru.md](DEVICE_GATEWAY.ru.md).
