# ADR-006: Artifact Factory renderers (python-pptx / python-docx + optional LibreOffice)

- **Status:** Accepted (2026-12-18)
- **Context:** `doc_tool.py` (~1.3k LOC) hand-rolls OOXML via `zipfile` + XML strings. Layouts are limited; `slides: array<object>` is untyped; deck/doc gates in `chat.py` only count `doc_create` / fetch calls. No PDF/thumbnail QA. Target architecture already names an Artifact Factory plane.
- **Options considered:**
  1. **Keep hand OOXML** — zero deps, high maintenance, weak typography/tables/charts, hard visual QA.
  2. **`python-pptx` + `python-docx`** — mature OOXML writers, typed shapes/paragraphs, charts; still need our design system + QA.
  3. **docxtpl / Jinja templates only** — good for fixed forms; poor for free-form decks/reports from LLM structure.
  4. **LibreOffice headless alone** — excellent for PDF/preview QA and openability proof; not a content authoring API.
- **Decision:**
  - New package `packages/artifact_factory` owns brief → content models → design system → renderers → quality → delivery.
  - **Authoring:** adopt **`python-pptx`** and **`python-docx`** as the primary PPTX/DOCX renderers (pinned majors). Markdown/HTML stay lightweight adapters.
  - **QA:** deterministic structural checks always (models + ZIP/OOXML bounds heuristics). **LibreOffice** (`soffice`) is an **optional** worker/job for PDF + page thumbnails — not required for unit CI.
  - **Migration:** `doc_create` remains the Hub tool contract; it validates through typed models and delegates render to the factory. Legacy hand OOXML path kept behind `AIHUB_ARTIFACT_LEGACY=1` until golden evals pass on the new path, then removed.
  - **GOST:** profile `gost_oriented` exists; do **not** claim ГОСТ-compliance until golden tests cover applicable requirements.
- **Consequences:**
  - Add workspace package + deps; `chat.py` must call factory gates/helpers, not embed Office XML.
  - Visual “professional” claims require golden fixtures + QA scores, not prompt length.
  - Heavy LO tests in a separate CI job / marker `libreoffice`.
