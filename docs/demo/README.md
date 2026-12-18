# Public proof — reproducible demos

These scenarios are **wired to repository tests and mocks**. They do not invent screenshots, cost savings, or uptime.

Runner (from repo root):

```bash
# Windows PowerShell or Unix
uv sync --all-packages
uv run python scripts/demo_scenarios.py --list
uv run python scripts/demo_scenarios.py --all
# or one:
uv run python scripts/demo_scenarios.py --scenario mcp_chat
```

Environment for all demos:

```text
LLM_MOCK=1
AIHUB_SKIP_ARQ=1
AIHUB_ALLOW_INLINE_TASKS=1
AIHUB_APPROVALS_MEMORY=1
AIHUB_INTEGRATIONS_MOCK=1
```

| # | Scenario | Command / evidence | Status claim allowed |
|---|----------|--------------------|----------------------|
| 1 | MCP server → tool used from chat | `pytest tests/test_mcp_chat_loop.py -q` | MCP **beta** |
| 2 | Codebase issue → plan → isolated fix → tests → PR | `pytest tests/test_integrations_framework.py -q` + docs note: full coding sandbox e2e is experimental | Integrations **beta**; sandbox **experimental** |
| 3 | PPTX/DOCX + render QA | `pytest tests/test_artifact_factory.py -q` (LibreOffice marker optional, not required) | Artifacts **beta**; visual QA optional |
| 4 | Meeting summary → tasks | `pytest tests/test_integrations_framework.py -q` (meeting consent path) | Meeting connector **beta** |
| 5 | 5xx incident → evidence → safe runbook | `pytest tests/test_ops_incidents.py -q` | Ops **beta**; L1 simulated |

## Screenshot policy

- Prefer capturing **your** local Web/VS Code session after a green demo run  
- Do not commit fabricated “before/after cost” charts  
- Store optional real screenshots under `docs/demo/screenshots/` with a one-line caption file (`*.txt`) describing host + date + command  

## Failure honesty

If a scenario fails, the launch post must say it failed — not skip silently.  
`scripts/demo_scenarios.py` exits non-zero if any selected scenario fails; it does not hide pytest skips unless the test module itself marks them.
