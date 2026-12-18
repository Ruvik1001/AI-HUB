# PROGRESS — Prompt 08 (Artifact Factory quality / visual QA)

| Field | Value |
|-------|--------|
| Date (UTC) | 2026-12-18 |
| Prompt | `tmp/prompts/08_HUB_ARTIFACT_FACTORY.md` |
| Status | **DONE_WITH_LIMITATIONS** |
| Real LibreOffice CI container / raster golden snapshots | **NOT RUN** (marker `libreoffice` skipped here) |
| Dual-provider LLM vision eval (upload) | Opt-in harness only; third-party upload **disabled** by default |
| Push | not performed (Rule 10) |
| Baseline HEAD | `e2229db` (dirty; prompts 00–08 uncommitted) |

## Scope

Client-usable DOCX/PPTX via typed content → deterministic renderer → OOXML QA → optional LO PDF → geometry/vision → bounded repair → package with provenance. Honest `visual_qa_ready` vs `visual_check_not_performed`.

## Findings

| Item | Result |
|------|--------|
| G-10 silent visual pass without LO | **Mitigated** — stub/missing LO → `visual_check_not_performed`; `visual_qa_ready` only with real LO |
| Pipeline already partial at HEAD | Extended honesty, archetypes, package, capabilities, Dockerfile.artifact |
| Live LO + page snapshots in CI | **NOT RUN** on this host |

## Implemented

- QA schema: `visual_check_not_performed`, `visual_qa_ready`, `client_ready`; `passed` = structural only
- Engine: never promote stub PDF to visual ready; advisory heuristics only
- Package + provenance companions; delivery stores provenance
- Required golden archetypes (proposal, executive, architecture, pitch, roadmap, research, status, tech docs)
- Rubric dimensions; opt-in `eval_providers.py` (local scores; no user-doc upload)
- `capabilities.artifact_capability_report` + product `/capabilities` fields
- `deploy/docker/Dockerfile.artifact` (non-root, no secrets, `/jobs` only) — pin digest at build
- Docs: RENDERING_AND_VISUAL_QA (+ru), features

## Tests

| Command | Result |
|---------|--------|
| `pytest tests/test_artifact_factory.py -q` | **17 passed, 1 skipped** (`libreoffice`) |
| Live LO export + raster golden snapshots | **NOT RUN** |
| Provider eval with real OpenAI+Anthropic upload | **NOT RUN** (opt-in; upload denied by default) |

## Security impact

- No secrets in vision briefs; third-party eval upload fail-closed
- LO container runs as uid 10001; stub PDF cannot claim `visual_qa=ready`

## Migration

- Production: `AIHUB_ARTIFACT_ALLOW_STUB_PDF=0`, `AIHUB_EXECUTION_PROFILE=production`, provide soffice or pinned `AIHUB_IMAGE_ARTIFACT`
- UI/API: treat `visual_qa_ready` separately from structural `qa.passed`
- Opt-in eval: `AIHUB_ARTIFACT_PROVIDER_EVAL=1` (local); upload requires extra explicit env

## Known limitations

- Soft LO isolation on host PATH vs full gVisor/network namespace **NOT VERIFIED**
- Vision LLM is advisory; default is heuristic-only
- Pixel-diff golden PDF snapshots not checked in without LO job
- GOST profile still not a compliance claim

## Next

Prompt **09**. Optional: wire CI `libreoffice` job with pinned `Dockerfile.artifact` digest.
