# PROGRESS — Prompt 14 (Product UX, onboarding, a11y, truthful capabilities)

| Field | Value |
|-------|--------|
| Date (UTC) | 2026-12-18 |
| Prompt | user PROMPT 14 |
| Status | **DONE_WITH_LIMITATIONS** |
| Full browser usability session (Compose up) | **NOT RUN** (audit from shipped UI + capabilities contract) |
| Playwright E2E against live stack | **NOT RUN** |
| axe / screenshot light+dark matrix | **NOT RUN** |
| Push | not performed (Rule 10) |
| Baseline HEAD | `e2229db` (dirty; prompts 00–14 uncommitted) |

## Scope

Web control plane as a usable product: first-run setup, truthful capabilities, clearer errors/context/cost, design tokens + a11y basics, RU/EN chrome, Playwright scaffold — without inventing backend features.

## Usability audit

See `docs/ux/USABILITY_AUDIT_14.md`. No redesign-from-guesswork; changes map to audit findings.

## Implemented

- `/setup` first-run wizard (admin → hub → provider format-check → model → budgets → storage → integrations → backup → security)
- Capability-truthful `StatusBadge` on Models/Skills/Integrations/MCP/Projects/Settings (no hardcoded beta)
- `ContextBar` on Home/Chat; chat deep-link `?id=`; Home setup CTA when `config_required`
- Shared `ErrorPanel` / `EmptyState` / `LoadingState` / `AuthRequired`; recovery hints in `lib/errors.ts`
- Minimal EN/RU i18n (`lib/i18n.ts`) + theme toggle + skip-link + focus-visible + reduced motion
- Secrets test API honesty: `live_connect: false`, format-only message
- Settings security panel (honest about missing token/retention UIs)
- Operator docs EN/RU; Playwright config + `e2e/smoke.spec.ts`
- Matrix row 21 / G-19 Partial

## Tests

| Command | Result |
|---------|--------|
| `npx tsc --noEmit` (apps/web) | **PASS** |
| `npm run test:e2e` | **NOT RUN** (needs running web + optionally credentials) |
| Full a11y axe suite | **NOT RUN** |

## Known limitations

- OAuth Connect button still absent (honest copy only)
- Secrets not persisted from UI (env/host only)
- Artifact download / full task timeline polish partial
- Playwright install browsers + live E2E left to operators
- Mixed historical RU strings remain in Chat body (chrome localized)

## Acceptance residual

Operator path improved via Setup + docs; normal user gets context/cost/errors more clearly. Full “install without developer” still requires host env/compose knowledge. E2E matrix remains **NOT RUN**.
