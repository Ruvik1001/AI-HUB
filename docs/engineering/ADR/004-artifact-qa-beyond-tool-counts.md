# ADR-004: Artifact quality requires render/QA, not only tool gates

- **Status:** Accepted (2026-12-18)
- **Context:** `presentation` skill + deck gates increase `doc_create` calls but do not inspect PPTX/DOCX visually. Renderer is hand-rolled OOXML.
- **Decision:** Treat call-count gates as interim safety. Target pipeline separates content model, render adapters, and preview QA. Skills remain non-executable instructions.
- **Consequences:** Invest in schema+renderer tests before more prompt engineering; visual QA can start with structural ZIP/XML checks before full PDF raster.
