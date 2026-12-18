# ADR-005: Split god modules only behind characterization tests

- **Status:** Accepted (2026-12-18)
- **Context:** `chat.py`, `doc_tool.py`, `chatPanel.ts`, bot/telegram routers are oversized; `_monolith_snapshot.py` is dead weight.
- **Decision:** No mass rewrite. Add characterization/API tests first; extract pure modules behind stable facades (`POST /chat`, `execute_tool_call`, extension `activate`). Delete snapshot after import-graph proof.
- **Consequences:** Slower visible refactors; lower regression risk; aligns with engineering rules DoD.
