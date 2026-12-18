# Migration plan (strangler)

See audit §9. Summary:

| Stage | Status after Prompt 24 |
|-------|------------------------|
| A Audit/docs/contracts | **PASS** (docs + markers) |
| B Job durability + role isolation | **PARTIAL** — lease/outbox existed; role peek-claim **PASS** unit; live ARQ kill still NOT RUN |
| C MCP process isolation | **PARTIAL** — degradation honesty; full MCP service **not** extracted |
| D Heavy workload workers | **PARTIAL** — compose pools exist; more handlers to offload |
| E Horizontal API | **PARTIAL** — docs/capacity; multi-API drill NOT RUN |
| F Test/load/chaos | **PARTIAL** — harnesses + new unit; measured load/chaos NOT RUN |
| G Positioning | **PASS** — README starter vs scale wording |

Russian: [MIGRATION_PLAN.ru.md](MIGRATION_PLAN.ru.md).
