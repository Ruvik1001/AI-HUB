# Inter-service contracts

| Contract | Versioning | Location |
|----------|------------|----------|
| Public HTTP `/api/v1` | expand/contract | OpenAPI via FastAPI; Hub↔IDE JSON |
| Job envelope | `schema_version` on checkpoint | `ai_hub_tasks.envelope` |
| Events | `EVENT_SCHEMA_VERSION` | `ai_hub_core.contracts` |
| Worker role ↔ handler | prefix map | `ai_hub_worker.roles` |
| Observability baggage | trace/job/tenant | `ai_hub_core.observability` |

**Forbidden:** importing another service’s ORM models across process boundaries for writes; cyclic package edges.

Contract tests today: architecture check, hub-ide contract, envelope compatibility helpers. Full consumer-driven Pact matrix: **PARTIAL / future**.

Russian: [INTER_SERVICE_CONTRACTS.ru.md](INTER_SERVICE_CONTRACTS.ru.md).
