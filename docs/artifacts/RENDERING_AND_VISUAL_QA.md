# Artifact rendering & visual QA

**Code:** `packages/artifact_factory/` — content models → design system → OOXML renderers → render pipeline → geometry/vision QA → bounded repair  
**Runbook:** [renderer-failure.md](../operations/runbooks/renderer-failure.md)

## Separation of concerns

| Layer | Responsibility | Not allowed |
|-------|----------------|-------------|
| Content model (`content_models.py`) | Typed deck/doc fields, lengths, layouts | OOXML / EMUs |
| Design system (`design_system.py`) | Theme, fonts, margins, contrast inputs | LLM prose |
| Renderer (`renderers/*`) | Deterministic python-pptx / python-docx | Calling LLM |
| Render pipeline (`render/`) | Validate, workspace, LibreOffice PDF, raster, cleanup | Mutating content model |
| QA (`qa/`) | Structural + geometry + vision report | Silent pass |
| Repair (`qa/repair.py`) | Patch **typed model** then full re-render | “Rewrite from screenshot only” |

## Pipeline

```
validate bytes/type/size
  → temp workspace
  → LibreOffice --headless → PDF (or explicit CI stub PDF)
  → rasterize pages (pypdfium2 or FakeRaster)
  → geometry QA (model + OOXML fonts/overlap/density)
  → vision QA (images + safe brief + rubric; no secrets)
  → structured VisualQAReport
  → cleanup (unless AIHUB_ARTIFACT_RETAIN_RENDERS=1)
```

## Status taxonomy (must be visible)

| Status | Meaning |
|--------|---------|
| `structural_pass` / `structural_fail` | Model + OOXML checks |
| `visual_pass` / `visual_fail` | Geometry (+ vision) after **real** LibreOffice PDF |
| `visual_check_not_performed` | LO/renderer unavailable or stub PDF — **never** silent downgrade |
| `render_failed` | PDF/raster failed (timeout, corrupt, LO error) |
| `qa_skipped` | Vision provider unavailable — advisory only |
| `repair_exhausted` | Hit iteration/time/token/cost cap |

| Flag | Meaning |
|------|---------|
| `qa.passed` | Structural OOXML OK (not a client visual claim) |
| `qa.visual_qa_ready` | **Only** when LibreOffice used and visual_pass | 
| `qa.visual_check_not_performed` | Must be true when `visual_qa_ready` is false due to missing LO |

**Rule:** Never claim `visual_qa=ready` in product capabilities without LibreOffice/pinned artifact image. Stub PDF is CI-only and must emit `visual_check_not_performed`.

## Repair budgets

Defaults: `max_iterations=2–3`, time 120s, token/cost caps. Each iteration: patch typed model → render → full QA.

## Env

| Variable | Purpose |
|----------|---------|
| `AIHUB_ARTIFACT_LIBREOFFICE=1` | Request real soffice conversion |
| `AIHUB_ARTIFACT_ALLOW_STUB_PDF` | `0` in production; default allow outside production |
| `AIHUB_ARTIFACT_FAKE_RASTER=1` | Force FakeRasterBackend |
| `AIHUB_ARTIFACT_RETAIN_RENDERS=1` | Keep before/after workspace for eval |
| `AIHUB_ARTIFACT_LO_TIMEOUT` | LibreOffice seconds (default 120) |

## Golden / regression

`evals/golden/{pptx,docx}/cases.yaml` — business report, technical design, executive/metrics/tutorial/proposal, RU/EN mixed.  
Runner: `ai_hub_artifact_factory.golden.run_all_golden()` → `to_regression_dict()` machine-readable scores.

## Sample report shape

See `VisualQAReport.to_dict()` — per-issue `page`, `severity`, `issue_type`, `evidence`, `suggested_fix`, `confidence`, plus `statuses` and `sample_fixes`.
