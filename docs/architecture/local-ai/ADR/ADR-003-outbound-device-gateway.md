# ADR-003 (Local AI): Outbound-only Client Device Gateway

- **Status:** Accepted (design)
- **Context:** Scenario B needs Hub→device work without exposing inference on the public Internet.
- **Decision:** Runtime initiates outbound HTTPS (long-poll or client WebSocket) to Hub Device Gateway. Reuse durable Job Service leases. Pattern inspired by existing IDE `bridge` poll for `local_*` tools — but **new** job kinds and credentials for inference.
- **Rejected:** Inbound port-forward; Hub SSH into user PC; stuffing LLM into `local-bridge` FS protocol.
- **Consequences:** NAT/firewall friendly; requires pairing UX; at-least-once + idempotent results.

Russian: [ADR-003-outbound-device-gateway.ru.md](ADR-003-outbound-device-gateway.ru.md).
