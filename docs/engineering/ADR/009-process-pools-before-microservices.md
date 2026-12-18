# ADR-009: Process pools before microservices

- **Status:** Accepted (2026-12-19, Prompt 24)
- **Context:** Prompt 24 asks for fault isolation and horizontal scale without rewriting into many Git repos.
- **Decision:** Keep modular monolith packages; scale via **Compose worker roles** + peek-before-claim handler isolation; extract MCP/Artifact as separate **network services** only when Stage C/D criteria in SERVICE_EXTRACTION are met.
- **Rejected:** One microservice per Python package; Kafka/Temporal required day-one; claiming 1000 VU without measurement.
- **Consequences:** Faster iteration; must enforce role filters and durable jobs; document degradation honestly.

Russian: [009-process-pools-before-microservices.ru.md](009-process-pools-before-microservices.ru.md).
