# ADR-001 (Local AI): Single Local Inference Runtime process

- **Status:** Proposed → **Accepted** for Stage 1 design (2026-12-19)
- **Context:** Prompt lists 13 components; microservice sprawl on user PCs is harmful.
- **Decision:** Pack profiler, registry, installer, adapters, scheduler, residency, local router, fallback, eval, cost into **one** Local Inference Runtime OS process. UI stays in IDE; Gateway on Hub.
- **Alternatives rejected:** One process per component; inference inside Extension Host; inference inside Hub API.
- **Consequences:** Simpler install/ops; internal module boundaries still required for tests; scale-out multi-GPU may later add worker threads/processes **under** the same supervisor.

Russian: [ADR-001-single-local-runtime-process.ru.md](ADR-001-single-local-runtime-process.ru.md).
