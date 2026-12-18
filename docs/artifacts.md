# Artifact Factory

Documents and presentations are produced by a dedicated factory — not by longer prompts.

**Agents ≠ artifacts.** Chat orchestrates; `packages/artifact_factory` owns brief → typed content → design system → render → QA → delivery.

## Pipeline

1. **Brief** — goal, audience, format, brand, constraints (`brief.py`)
2. **Research / fact bank** — citations with dates/uncertainty (`research.py`); no invented metrics
3. **Content models** — Pydantic contracts per slide layout / DOCX profile (`content_models.py`); `extra=forbid`
4. **Design system** — multiple theme templates (`neutral_pro`, `slate_dark`, `paper_light`, `teal_ops`)
5. **Renderers** — `python-pptx` / `python-docx` (+ md/html adapters). ADR: [006](engineering/ADR/006-artifact-factory-renderers.md)
6. **Quality** — deterministic structural OOXML checks always; LibreOffice PDF preview optional (`AIHUB_ARTIFACT_LIBREOFFICE=1`)
7. **Delivery** — primary file + `.qa.json` + optional `.md` / `.preview.pdf`

`doc_create` remains the Hub tool entry; Office logic does not live in `chat.py`. Delivery gates use `artifact_factory.gates` (call counts = interim safety, **not** quality proof).

## DOCX profiles

`general` | `business_report` | `technical_spec` | `runbook` | `proposal` | `gost_oriented`

`gost_oriented` is a **layout profile**. Do not claim ГОСТ compliance until golden tests cover applicable requirements (`gost_compliance_claimed` is always false today).

## Golden evals

- PPTX ≥10 cases: `packages/artifact_factory/evals/golden/pptx/`
- DOCX ≥10 cases: `packages/artifact_factory/evals/golden/docx/`
- CI: `pytest tests/test_artifact_factory.py` (structural)
- Optional: `pytest -m libreoffice` when `soffice` is installed

## Escape hatch

`AIHUB_ARTIFACT_LEGACY=1` forces the previous hand-rolled OOXML path in `doc_tool.py` during migration.

## Russian

[artifacts.ru.md](artifacts.ru.md)
