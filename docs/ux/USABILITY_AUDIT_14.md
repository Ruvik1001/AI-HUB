# Usability audit — Prompt 14 (2026-12-18)

Method: codebase walk + page inventory of `apps/web` against a live-capability contract (`/api/v1/product/capabilities`). Full browser session against Compose **NOT RUN** in this pass when API/web were not already up; findings still grounded in shipped UI code (not speculative redesign).

## Findings → actions

| Finding | Severity | Action taken |
|---------|----------|--------------|
| No first-run wizard | High | Added `/setup` checklist + operator docs |
| Hardcoded `beta` badges on feature pages | High | Badges bound to capabilities API |
| Secrets “test” implied live connect | High | API + UI label format-only / `live_connect: false` |
| Mixed RU/EN chrome | Med | Minimal i18n toggle EN/RU for nav |
| Weak error recovery | Med | `ErrorPanel` + `parseApiError` recovery hints |
| Chats on Home not clickable | Med | Links to `/chat?id=` |
| No design tokens for light / reduced motion | Med | `data-theme` + reduced-motion CSS |
| No Playwright | Med | Scaffold `e2e/smoke.spec.ts` — execution **NOT RUN** until stack+deps |
| OAuth Connect missing | Known | Honest copy on Integrations; no fake Connect button |
| Artifact download / full a11y axe suite | Gap | Remains partial / NOT RUN |

## Acceptance residual

- Operator can follow Setup + docs without inventing env steps — **improved**, still needs host secrets.env
- Normal user sees context bar (model/cost/capabilities) + clearer errors — **partial**
- Playwright full matrix (approval, artifact, MCP grant, roles, screenshots light/dark) — **NOT RUN**
