# ADR-001: Keep modular monolith

- **Status:** Accepted (reaffirmed 2026-12-18)
- **Context:** Product needs multiple surfaces (API, worker, bot, web, VS Code) but team/size does not justify distributed systems yet.
- **Decision:** One deployable hub instance (Compose); domain Python packages; separate processes only where isolation or runtime requires (API/worker/bot/web).
- **Consequences:** Scale by vertical package boundaries and workers; reject Kafka/K8s/Temporal unless requirements prove necessity.
