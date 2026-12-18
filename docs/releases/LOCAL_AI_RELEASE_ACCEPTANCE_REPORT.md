# Local AI Platform — Release Acceptance Report

| Field | Value |
|-------|--------|
| Date (UTC) | 2026-12-19 |
| Stages covered | Local AI 1–11 (+ prior platform prompts) |
| **Verdict** | **READY FOR LIMITED BETA** |

Russian: [LOCAL_AI_RELEASE_ACCEPTANCE_REPORT.ru.md](LOCAL_AI_RELEASE_ACCEPTANCE_REPORT.ru.md).

---

## 1. Implemented components (factual)

| Component | Location | Status |
|-----------|----------|--------|
| Inference contracts | `packages/llm` | Done |
| Local Inference Runtime | `apps/local-runtime` | Done |
| Hardware Profiler / Snapshot | `ai_hub_local_runtime.profiler` | Done |
| Model Registry / Installer | `ai_hub_local_runtime.registry` | Done |
| Adaptive Scheduler / Residency | `scheduler` + `residency` | Done |
| Task Router / Privacy / Fallback / Cost | `packages/llm` | Done |
| Device Gateway | `packages/agents/device_gateway` | Done |
| IDE Local AI Manager | `AI-HUB-IDE/extensions/ai-hub` | Done |
| Hardening (isolation, metrics, privilege, diagnose) | `hardening` | Done |
| Operator docs | `docs/local-ai/*` | Done |

## 2. Platforms / runtimes / formats

| Target | Packaging | Automated verification |
|--------|-----------|------------------------|
| Windows x64 | Wheel built (`ai_hub_local_runtime-0.1.0-py3-none-any.whl`) | Unit/integration/e2e/hardening on this host |
| Linux x64 | Wheel recipe + CI `local-ai` job | CI gate added (runner results when workflow runs) |
| Windows ARM64 | Recipe only | **NOT VERIFIED** |
| Linux ARM64 | Recipe only | **NOT VERIFIED** |
| macOS Apple Silicon / Intel | Recipe only | **NOT VERIFIED** |

| Runtime adapter | Default CI | Live opt-in |
|-----------------|------------|-------------|
| `fixture` | Yes | — |
| `ollama` | No | `@pytest.mark.live_ollama` |
| `llamacpp` | No | `@pytest.mark.live_llamacpp` |

| Weight formats | Registry support |
|----------------|------------------|
| GGUF (primary) | Yes |
| Other catalog formats | Per catalog entry + adapter capability |

**IDE / Runtime packages do not include model weights.**

## 3. Tests executed (this acceptance run)

| Suite | Result |
|-------|--------|
| `test_local_ai_hardware_profiles` + regression + e2e + performance | **18 passed** |
| Broader Local AI (hardening, scheduler, gateway, task router, …) | **75 passed** |
| Skipped / not run here | Live Ollama/llama.cpp, full IDE GUI click-through, macOS/ARM runners |

Skipped opt-in markers are **not** counted as PASS.

## 4. Builds

- `uv build --package ai-hub-local-runtime` → sdist + wheel under `dist/local-runtime/`
- Guard: packaging script refuses large `.gguf`/`.safetensors` in dist
- CI: `local-ai` (ubuntu) + `local-ai-windows` jobs; both required by `gates`

## 5. Security

- Loopback bind, auth, origin, rate limit, registry SSRF/zip-slip/symlink
- Runtime chat **403** on `tools`
- Diagnostics/logs redact secrets and prompts
- Stage 10 deadlock regression covered

## 6. Performance (measured — fixture only)

Source artifact: `dist/local-runtime/local_ai_fixture_perf.json` (2026-12-19, Windows 10, Python 3.12.16, AMD64).

| Metric | Value | Notes |
|--------|-------|-------|
| Environment | Windows-10 / fixture-tiny | Not a GGUF benchmark |
| Quantization / context | n/a-fixture | — |
| Hardware profile | host-unsimulated-fixture-only | — |
| `runtime_start_ms` | 1468.004 | Lifespan + fixture engine start |
| `model_load_ms` | 0.016 | Fixture bookkeeping |
| `api_latency_ms_avg` | 547.04 | n=3 |
| `api_latency_ms_min` / `max` | 98.055 / 910.928 | — |
| `first_token_ms` | 910.928 | First of three samples |
| `tokens_per_sec` | **null** | Not applicable for fixture |
| `peak_ram_mb` / `peak_vram_mb` | **null** | Not sampled in this harness |
| `model_unload_ms` | 0.004 | — |

Do **not** publish these as production model throughput.

## 7. Limitations / residual risks

See [KNOWN_LIMITATIONS.md](../local-ai/KNOWN_LIMITATIONS.md).

Critical open items blocking **READY FOR PRODUCTION**:

1. Cross-platform runners (macOS/ARM) not green.
2. Live engine (Ollama/llama.cpp) not in default CI.
3. Device Gateway durability / HA not production-proven.
4. Full desktop installer UX beyond wheel + docs is limited.
5. Peak RAM/VRAM and tokens/sec for real GGUF models **NOT RUN** in this report.

## 8. Deploy / update / rollback

- Install / update / remove: [packaging/local-runtime/INSTALL.md](../../packaging/local-runtime/INSTALL.md)
- Checklist: [docs/local-ai/RELEASE_CHECKLIST.md](../local-ai/RELEASE_CHECKLIST.md)
- No production publish performed (rule 13).

## 9. Verdict rationale

**READY FOR LIMITED BETA** — core Runtime, scheduler, registry, privacy/router hooks, device gateway, IDE manager, hardening, docs, packaging, and automated fixture tests are in place and green on verified hosts.  
**Not READY FOR PRODUCTION** — unverified platforms, live-engine CI gaps, and incomplete production ops/HA evidence.
