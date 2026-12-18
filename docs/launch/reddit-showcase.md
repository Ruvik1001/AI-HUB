# Reddit draft — honest project showcase

> Post to a relevant subreddit (e.g. r/selfhosted, r/LocalLLaMA, r/fastapi) **once**. No crosspost spam. No affiliate links. No “game-changing” adjectives.

## Title

[Project] AI Hub Factory — self-hosted team AI hub (FastAPI/Compose). MCP beta, budgets, VS Code bridge. Looking for tough feedback.

## Body

Hey — sharing a **self-hosted** project I’ve been building for a small team (~5): one hub for chat continuum (Web/Telegram/VS Code), agents/skills, DOCX/PPTX factory, SaaS integrations, and an ops incident plane with **allowlisted** remediation only.

### What works today (pilot / beta)

- Compose-per-hub install  
- JWT auth, hub_id scoping, usage budgets  
- Chat with OpenAI-compatible providers (or `LLM_MOCK` for tests)  
- MCP **in chat when granted** — labeled **beta**, not GA  
- Artifact structural QA; LibreOffice visual QA optional  
- Ops: normalize alerts → incident → evidence → L0/L1 runbook ceilings  

### What does **not** work / not claimed

- Not a multi-tenant cloud SaaS  
- Not SOC2/ISO certified  
- No invented cost/uptime numbers  
- Streaming chat not GA  
- Worker RLS GUC still a known risk (documented)  
- Performance baselines not published as marketing  

### Repro

```text
docs/demo/README.md
uv run python scripts/demo_scenarios.py --all
docs/features.md
SECURITY.md
```

### Ask

I’d like critical feedback on: threat model gaps, MCP grant UX, whether the ops L0–L4 split is clear, and anything in the README that still smells like overclaim.

Happy to answer technical questions. Please report vulns via SECURITY.md, not public exploit threads.

---

**Do not** paste this into five subreddits the same day. Customize the ask to the community.
