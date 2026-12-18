# Commercial readiness matrix — 2026-12-18

Legend: **PASS** / **FAIL** / **PARTIAL** / **BLOCKED** / **NOT RUN** / **NOT VERIFIED**.  
Evidence must not be conflated across columns.

Baseline SHAs: Platform `e2229db` · IDE `b2494fc`.

| # | Area | Code | Unit | CI integration | Staging drill | Production | Overall | Gap IDs |
|---|------|------|------|----------------|---------------|------------|---------|---------|
| 1 | RLS fail-closed + `aihub_app` | PASS | PASS | PASS (postgres job) | NOT RUN | NOT VERIFIED | **PARTIAL** | G-01 |
| 2 | MCP grants + revoke + pre_side_effect | PASS | PASS | PASS (sqlite/API + chat loop) | NOT RUN | NOT VERIFIED | **PARTIAL** | G-08 |
| 3 | MCP STDIO container sandbox | PASS | PASS | NOT RUN (no dind proof here) | NOT RUN | NOT VERIFIED | **PARTIAL** | G-08 |
| 3b | MCP session pool + Streamable HTTP ref | PASS | PASS | PASS (unit + local uvicorn) | NOT RUN staging | NOT VERIFIED | **PARTIAL** | G-08 |
| 4 | MCP HTTP SSRF/pin/redirect | PASS | PASS | NOT RUN | NOT RUN | NOT VERIFIED | **PARTIAL** | — |
| 5 | Local FS bridge | PASS | PASS | PASS (protocol/auth/fs unit) | NOT RUN | NOT VERIFIED | **PARTIAL** | G-17 Closed |
| 6 | Workstation shell / typed exec | PASS | PASS | PASS (ext + py unit) | NOT RUN E2E UI | NOT VERIFIED | **PARTIAL** | G-06 |
| 7 | Durable jobs / leases / outbox | PASS (envelope+fence+DLQ+UI) | PASS (faults+approval) | PARTIAL (PG optional; ARQ skipped) | NOT RUN kill/restart | NOT VERIFIED | **PARTIAL** | G-07 |
| 8 | GitHub Issue→Draft PR coding agent | PASS (fixture sandbox+test gate) | PASS | NOT RUN live GH/LLM | NOT RUN | NOT VERIFIED | **PARTIAL** | G-04, G-05 |
| 9 | Backup encrypt + restore | PASS | PASS (crypto) | PASS (drill job in CI) | NOT RUN this host | NOT VERIFIED | **PARTIAL** | G-03 |
| 10 | Artifact DOCX/PPTX + visual QA | PASS (honesty+package) | PASS golden+edge | libreoffice often skip | NOT RUN | NOT VERIFIED | **PARTIAL** | G-10 |
| 11 | LLM real provider tools | PASS (contracts+routing+budget) | PASS (mock contract/eval) | LLM_MOCK + opt-in live_llm | NOT RUN live | NOT VERIFIED | **PARTIAL** | G-09 |
| 12 | Skills selection vs execution eval | PASS (lifecycle+deps+supply) | PASS (sel+exec suites) | CI unit; NOT RUN chat E2E | NOT RUN | NOT VERIFIED | **PARTIAL** | G-11 |
| 13 | Ops incident durability | PASS (PG upsert+dedup) | PASS sims+persist | NOT RUN multi-proc | NOT RUN live alerts | NOT VERIFIED | **PARTIAL** | G-02 |
| 14 | Compose / split-workers / migrate lock | PASS files + overlays | PASS config unit | config CI; staging up/down **NOT RUN** | NOT RUN upgrade drill | NOT VERIFIED | **PARTIAL** | G-14 |
| 15 | IDE upstream pin | PASS | — | — | — | — | **PASS** | — |
| 16 | IDE overlay claimed platforms | PASS | PASS scripts | CI designed | NOT RUN here | NOT VERIFIED | **PARTIAL** | — |
| 17 | IDE Electron installer | FAIL build | — | BLOCKED | NOT RUN | NOT VERIFIED | **BLOCKED** | G-12 |
| 18 | IDE signing / Open VSX publish | PARTIAL verify | PASS verify tests | BLOCKED secrets | NOT RUN | NOT VERIFIED | **BLOCKED** | G-13 |
| 19 | IDE↔Platform E2E UX | PARTIAL | extension unit | NOT RUN electron | NOT RUN | NOT VERIFIED | **NOT RUN** | G-15 |
| 20 | Observability / SLO | PASS (metrics/probes/SLO/harness) | PASS unit | NOT RUN prod scrape / k6 | NOT RUN chaos | NOT VERIFIED | **PARTIAL** | G-16 |
| 21 | Product UX / onboarding / a11y | PASS (setup+truth badges+i18n) | PASS tsc; Playwright scaffold | NOT RUN Playwright E2E | NOT RUN | NOT VERIFIED | **PARTIAL** | G-19 |
| 22 | Supply chain / release gates | PASS (VERSION/SBOM/workflows/docs) | PASS version+license unit | CI designed; tag publish **NOT RUN** | NOT RUN promote | NOT VERIFIED | **PARTIAL** | G-20 |

## Summary counts (overall column)

| Result | Count |
|--------|------:|
| PASS | 1 |
| PARTIAL | 14 |
| FAIL | 2 |
| BLOCKED | 2 |
| NOT RUN / NOT VERIFIED | 3 |

**Readiness recommendation (honest):** remains **`READY_FOR_LIMITED_BETA`** candidate only where single-tenant dedicated DB + mock/optional LLM + no claim of coding-agent GA / Electron installers / durable ops plane. **Not** multi-tenant production; **not** GA.

## Prompt dependency plan (02→23)

```
00 Rules (done)
01 Baseline (this)
02 Tenancy/RLS ──────────────┐
03 Backup/DR ────────────────┤ P0 data/security
04 MCP production ───────────┤
05 Local execution (G-06) ───┘
06 Durable jobs (G-07, echo debt)
07 Coding agent (G-04) ← needs 06 + integrations honesty
08 Artifact factory (G-10)
09 LLM evals (G-09)
10 Skills (G-11)
11 Integrations polish
12 Incident automation (G-02) ← P0 durability
13 Observability (G-16)
14 Product UX (G-19)
15 Architecture/deploy (G-14)
16 Supply chain
17 IDE upstream sync
18 IDE Electron (G-12) ← after Node pin
19 IDE UX
20 IDE signing (G-13)
21 IDE↔Platform E2E (G-15) ← needs 18 + Platform API stable
22 OSS community release
23 Final acceptance ← all P0 closed with evidence
```
