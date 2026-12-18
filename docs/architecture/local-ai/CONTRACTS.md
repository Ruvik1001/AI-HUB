# Local AI Platform — public contracts (Stage 2)

Agents and Hub services depend on these types — **not** on Ollama, llama.cpp, vLLM, or cloud SDK names.

| Contract | Package path | Role |
|----------|--------------|------|
| `InferenceProvider` | `ai_hub_llm.inference.provider` | Unified generate / chat / stream / tools / structured / cancel / health / capabilities |
| `TaskRequirements` + profiles | `ai_hub_llm.inference.task_requirements`, `.profiles` | Typed task needs + named profiles with concrete fields |
| `ModelDescriptor` | `ai_hub_llm.inference.model_descriptor` | Catalog identity; **measured** vs **quality** separated |
| Negotiation | `ai_hub_llm.inference.negotiation` | `LOCAL_AI_API_VERSION`, capability agree/refuse/degrade |
| `RoutingDecision.executor` | `ai_hub_llm.contracts` | `cloud` \| `colocated_local` \| `device` \| `mock` (ADR-002) |

## API version

- Wire version: `LOCAL_AI_API_VERSION` (`1.0.0`)
- Payload schema: `CONTRACT_SCHEMA_VERSION` (`1`)
- Major mismatch → `UnsupportedCapabilityError` / negotiation `ok=False`
- Unknown capability flags → **refused** (fail-closed)

## Executor semantics

| Value | Meaning |
|-------|---------|
| `cloud` | Remote OpenAI-compatible / vendor APIs |
| `colocated_local` | Hub-host Ollama/vLLM (`privacy_local` catalog) |
| `device` | Workstation Local Inference Runtime (separate OS process) |
| `mock` | Test/dev only — never production PASS evidence |

## Honest capabilities

Adapters must set capability flags only when the runtime implements the op. Claiming `tools` / `streaming` / `structured_output` without support is a contract violation.

## Local Runtime wire (Stage 3)

Workstation process implements negotiation + OpenAI-compat subset on loopback — see [RUNTIME.md](RUNTIME.md). Agents still bind to `InferenceProvider` / logical `model_ref`, not engine brands.

## Tests

`tests/test_inference_contracts.py` — serde, schema bounds, negotiation, unknown flags, Backend↔Runtime handshake, routing `executor`.  
`tests/test_local_runtime_*.py` — Runtime process, adapters, loopback auth.

Russian: [CONTRACTS.ru.md](CONTRACTS.ru.md).
