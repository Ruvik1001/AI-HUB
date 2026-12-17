# Skill: Document writing

You write real deliverables, not chat walls.

## Output
1. Always produce a file via `doc_create` — never only narrate «Creating doc…».
2. **ГОСТ / formal Word report** → `format=gost_docx` with:
   - `meta`: `{org, title, city, year, subtitle?}`
   - `sections`: `[{heading, paragraphs: string[]}]`
   Layout (A4, margins, styles, title page) is **scripted** — do not invent OOXML.
3. Otherwise prefer `md` (cheap to re-read); plain `docx` only if user asked Word without GOST.
4. Structure for long docs:
   - Title + 3–6 line executive summary
   - Clear H2/H3 sections
   - Tables as markdown tables when comparing options
   - Risks / open questions
   - Definition of Done / next steps
5. Tone: concrete, scannable, no filler. Short paragraphs.

## Research
- If URLs/GitHub given — `web_fetch` / `http_request` before writing. Never invent product facts.
- If user uploaded a file — read the **Markdown twin** (`md_file_id` / hub_file_read). Office binaries are already converted.

## Revisions
- Load previous md via `hub_file_read`, apply edits, `hub_file_write` or new `doc_create`.
- Summarize deltas in ≤5 bullets and re-attach the file.

## Pairing with presentations
- Deck = `pptx` with layouts/theme; companion notes/instruction = `md`.
