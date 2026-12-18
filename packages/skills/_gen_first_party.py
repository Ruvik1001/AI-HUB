"""One-shot generator for first_party skills. Run: uv run python packages/skills/_gen_first_party.py"""

from __future__ import annotations

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent / "skills_catalog" / "first_party"

SKILLS: list[dict] = [
    {
        "id": "codebase-navigation",
        "name": "Repository discovery / codebase navigation",
        "category": "engineering",
        "summary": "Locate real files and symbols before editing.",
        "include": ["найди", "где ", "where", "репо", "repo", "файл", "path", "module", "класс"],
        "intents": ["debug", "implement", "refactor"],
        "required_tools": ["local_grep", "local_glob"],
        "modes": ["ask", "plan", "agent", "debug"],
        "risk": "read_only",
        "sections": ["Process", "Forbidden"],
        "body": """## Process
1. Use local_grep / local_glob (not invented paths).
2. Confirm with local_read before writing.
3. Cite concrete workspace paths in the answer.

## Forbidden
- Guessing file paths
- Claiming files exist without tool evidence
""",
    },
    {
        "id": "architecture-adr",
        "name": "Architecture review and ADR authoring",
        "category": "engineering",
        "summary": "Review architecture trade-offs and write ADRs.",
        "include": ["архитектур", "adr", "architecture", "trade-off", "модульн"],
        "intents": ["plan", "document", "review"],
        "modes": ["ask", "plan", "agent"],
        "risk": "read_only",
        "body": """## Process
1. State context, decision drivers, options.
2. Recommend one option with consequences.
3. Emit ADR markdown: Status/Context/Decision/Consequences.
""",
    },
    {
        "id": "requirements-to-plan",
        "name": "Requirements to implementation plan",
        "category": "engineering",
        "summary": "Turn requirements into a sequenced implementation plan.",
        "include": ["требования", "спланируй", "план задач", "implementation plan", "разбей"],
        "intents": ["plan", "implement"],
        "modes": ["plan", "ask", "agent"],
        "risk": "read_only",
        "body": """## Process
1. Clarify acceptance criteria.
2. Break into sequenced tasks with risks.
3. Do not implement until Agent mode / explicit ask.
""",
    },
    {
        "id": "tdd-test-strategy",
        "name": "TDD and test strategy",
        "category": "engineering",
        "summary": "Write failing tests first; cover success/fail/deny cases.",
        "include": ["tdd", "тест", "pytest", "unit test", "coverage"],
        "intents": ["implement", "review"],
        "modes": ["agent", "plan", "debug"],
        "risk": "write_reversible",
        "body": """## Process
1. Name cases: success, failure, permission denied, boundary.
2. Add/adjust tests before or with the change.
3. Report how to run them.
""",
    },
    {
        "id": "coding-implementation",
        "name": "Code implementation",
        "category": "engineering",
        "summary": "Minimal correct diffs matching project patterns.",
        "include": ["implement", "реализуй", "добав функ", "напиши код", "feature", "код", "code"],
        "intents": ["implement"],
        "required_tools": ["local_grep"],
        "modes": ["agent", "debug"],
        "risk": "write_reversible",
        "sections": ["Bar", "Process", "Forbidden"],
        "body": """## Bar
Production-minded code. Fast wrong answers are failures.

## Process
1. Navigate codebase first.
2. Plan ≤5 bullets.
3. Prefer local_apply_patch for surgical edits.
4. Verify with tests/lints when possible.
5. End with DoD.

## Forbidden
Fake APIs, inventing config keys, claiming done without artifacts.
""",
    },
    {
        "id": "safe-refactoring",
        "name": "Refactoring without regressions",
        "category": "engineering",
        "summary": "Behavior-preserving refactors with characterization tests.",
        "include": ["рефактор", "refactor", "упрости", "cleanup"],
        "intents": ["refactor"],
        "modes": ["agent", "plan"],
        "risk": "write_reversible",
        "body": """## Process
1. Characterization tests first.
2. Small reversible steps.
3. No behavior change unless requested.
""",
    },
    {
        "id": "code-review",
        "name": "Code / PR review",
        "category": "engineering",
        "summary": "Review for correctness, security, and maintainability.",
        "include": ["review", "ревью", "проверь pr", "code review"],
        "intents": ["review"],
        "modes": ["ask", "plan", "agent"],
        "risk": "read_only",
        "body": """## Process
Checklist: correctness, tests, security, secrets, API compatibility, clarity.
Separate blockers vs nits.
""",
    },
    {
        "id": "debugging-rca",
        "name": "Debugging and root cause analysis",
        "category": "engineering",
        "summary": "Hypothesize → reproduce → minimal fix → verify.",
        "include": ["debug", "баг", "bug", "traceback", "почему не", "rca"],
        "intents": ["debug", "diagnose"],
        "modes": ["debug", "agent", "ask"],
        "risk": "write_reversible",
        "body": """## Process
1. Capture symptoms and repro.
2. Form ranked hypotheses.
3. Minimal fix; verify.
4. Note residual risk.
""",
    },
    {
        "id": "performance-profiling",
        "name": "Performance profiling",
        "category": "engineering",
        "summary": "Find bottlenecks with evidence before optimizing.",
        "include": ["perf", "performance", "медленн", "latency", "профил"],
        "intents": ["diagnose", "analyze_data"],
        "modes": ["ask", "plan", "agent", "debug"],
        "risk": "read_only",
        "body": """## Process
Measure first. Identify hot path. Propose minimal change with expected impact.
""",
    },
    {
        "id": "api-design",
        "name": "API design and contracts",
        "category": "engineering",
        "summary": "Design stable HTTP/API contracts with compatibility.",
        "include": ["api design", "openapi", "endpoint", "контракт api"],
        "intents": ["plan", "implement"],
        "modes": ["plan", "ask", "agent"],
        "risk": "read_only",
        "body": """## Process
Define resources, errors, auth, pagination, compatibility. Prefer additive changes.
""",
    },
    {
        "id": "database-migrations",
        "name": "Database design and safe migrations",
        "category": "engineering",
        "summary": "Schema design with backward-compatible migrations.",
        "include": ["миграц", "migration", "schema", "alembic", "postgres"],
        "intents": ["implement", "plan"],
        "modes": ["plan", "agent"],
        "risk": "write_reversible",
        "body": """## Process
1. Backward-compatible migration first.
2. Expand/contract pattern for destructive changes.
3. Test on empty and existing DB.
""",
    },
    {
        "id": "app-security-review",
        "name": "Application security and threat modeling",
        "category": "engineering",
        "summary": "Threat model and secure coding review.",
        "include": ["threat", "security review", "owasp", "уязвим"],
        "intents": ["secure", "review"],
        "modes": ["ask", "plan", "agent"],
        "risk": "read_only",
        "body": """## Process
STRIDE-lite: spoofing, tampering, disclosure, DoS, elevation. Check authz on every action.
""",
    },
    {
        "id": "dependency-supply-chain",
        "name": "Dependency and supply-chain review",
        "category": "engineering",
        "summary": "Review dependencies for risk and license issues.",
        "include": ["dependency", "supply chain", "pip-audit", "cve"],
        "intents": ["secure", "review"],
        "modes": ["ask", "plan"],
        "risk": "read_only",
        "body": """## Process
Pin majors. Prefer audited packages. Note CVEs and license conflicts.
""",
    },
    {
        "id": "cicd-docker-release",
        "name": "CI/CD, Docker, release and rollback",
        "category": "engineering",
        "summary": "Pipelines, images, release checklist, rollback.",
        "include": ["ci/cd", "github actions", "docker", "rollback", "релиз", "deploy"],
        "intents": ["deploy", "plan"],
        "modes": ["plan", "agent", "ask"],
        "risk": "execute",
        "body": """## Process
CI must be honest. Release checklist: migrations, health, rollback path. No fake green.
""",
    },
    {
        "id": "prd-user-stories",
        "name": "PRD, user stories and acceptance criteria",
        "category": "product",
        "summary": "Write PRDs and testable acceptance criteria.",
        "include": ["prd", "user story", "acceptance criteria", "бэклог", "приоритет"],
        "intents": ["plan", "document"],
        "modes": ["ask", "plan"],
        "risk": "read_only",
        "body": """## Process
Problem, users, scope, non-goals, stories with Given/When/Then AC, priorities.
""",
    },
    {
        "id": "ux-accessibility",
        "name": "UX and accessibility review",
        "category": "product",
        "summary": "Review UX clarity and accessibility basics.",
        "include": ["ux", "a11y", "accessibility", "usability", "доступност"],
        "intents": ["review"],
        "modes": ["ask", "plan"],
        "risk": "read_only",
        "body": """## Process
Check hierarchy, contrast, keyboard, labels, error states, mobile.
""",
    },
    {
        "id": "frontend-engineering",
        "name": "Frontend engineering",
        "category": "product",
        "summary": "React/Next UI implementation matching existing design system.",
        "include": ["react", "next.js", "frontend", "компонент ui"],
        "intents": ["implement"],
        "modes": ["agent", "plan"],
        "risk": "write_reversible",
        "body": """## Process
Reuse existing components/tokens. Avoid new design systems. Test responsive layouts.
""",
    },
    {
        "id": "vscode-extension-engineering",
        "name": "VS Code extension engineering",
        "category": "product",
        "summary": "Extension host vs webview separation, CSP, message protocol.",
        "include": ["vscode extension", "webview", "chatPanel"],
        "intents": ["implement", "refactor"],
        "modes": ["agent", "plan"],
        "risk": "write_reversible",
        "body": """## Process
Split host logic from webview assets. Markdown sanitize. Sync extension version. Test message protocol.
""",
    },
    {
        "id": "data-analysis-charts",
        "name": "Data analysis and charts",
        "category": "product",
        "summary": "Analyze tabular data and propose honest charts.",
        "include": ["анализ данных", "chart", "csv", "график", "метрик"],
        "intents": ["analyze_data"],
        "modes": ["ask", "plan", "agent"],
        "risk": "read_only",
        "body": """## Process
State assumptions. Prefer simple charts. Never invent numbers.
""",
    },
    {
        "id": "technical-writing",
        "name": "Technical writing and API docs",
        "category": "documents",
        "summary": "Clear technical docs, runbooks, RFC/ADR.",
        "include": ["документац", "readme", "runbook", "rfc", "api docs"],
        "intents": ["document"],
        "modes": ["ask", "plan", "agent"],
        "risk": "write_reversible",
        "body": """## Process
Audience first. Structure: overview, steps, examples, pitfalls. Prefer short paragraphs.
""",
    },
    {
        "id": "research-with-citations",
        "name": "Research with citations",
        "category": "documents",
        "summary": "Evidence-backed research with URLs and confidence.",
        "include": ["research", "исследуй", "источник", "citation", "с ссылк"],
        "intents": ["document", "diagnose"],
        "required_tools": ["web_fetch"],
        "modes": ["ask", "plan", "agent"],
        "risk": "read_only",
        "body": """## Process
Use web_fetch. Cite URL + date. Separate facts vs inference. No fabricated sources.
""",
    },
    {
        "id": "presentation-narrative",
        "name": "Presentation narrative and slide design",
        "category": "documents",
        "summary": "Multipass decks with brand research and QA checklist.",
        "include": ["презентац", "pptx", "слайд", "pitch", "deck"],
        "intents": ["present"],
        "required_tools": ["doc_create"],
        "modes": ["agent", "plan"],
        "risk": "write_reversible",
        "sections": ["Process", "QA"],
        "body": """## Process
1. Brief: audience, goal, CTA.
2. Research + brand_extract when URL given.
3. Outline then doc_create(pptx) draft + final.
4. Varied layouts; real facts only.

## QA
No overflow walls of text; logo when available; final file attached.
""",
    },
    {
        "id": "visual-slide-qa",
        "name": "Visual slide QA",
        "category": "documents",
        "summary": "Check deck structure and common visual defects.",
        "include": ["qa презы", "slide qa", "проверь презентац"],
        "intents": ["review", "present"],
        "modes": ["ask", "agent"],
        "risk": "read_only",
        "body": """## Process
Check empty slides, duplicate titles, missing images, text density, contrast notes.
""",
    },
    {
        "id": "proposal-pitch",
        "name": "Proposal and pitch deck",
        "category": "documents",
        "summary": "Business proposal / pitch structure.",
        "include": ["pitch", "коммерческ предлож", "proposal"],
        "intents": ["present", "document"],
        "modes": ["plan", "agent"],
        "risk": "write_reversible",
        "body": """## Process
Problem → solution → proof → offer → ask. Keep claims evidence-backed.
""",
    },
    {
        "id": "incident-triage-5xx",
        "name": "Incident triage for HTTP 5xx",
        "category": "sre",
        "summary": "Diagnose 5xx with evidence from logs/metrics/traces.",
        "include": ["5xx", "500", "502", "503", "504", "incident", "outage"],
        "exclude": ["explain what HTTP 500 means", "что такое http 500"],
        "intents": ["diagnose"],
        "modes": ["ask", "plan", "debug", "agent"],
        "risk": "read_only",
        "outputs": ["incident_summary", "evidence", "next_actions"],
        "body": """## Process
1. Scope: service, time window, error rate.
2. Gather evidence (logs/metrics/traces) — do not invent.
3. Rank likely causes.
4. Propose safe next actions; production changes need approval.

## Outputs
incident_summary, evidence, next_actions
""",
    },
    {
        "id": "observability-analysis",
        "name": "Logs, metrics and traces analysis",
        "category": "sre",
        "summary": "Analyze telemetry without jumping to remediations.",
        "include": ["логи", "metrics", "traces", "observability", "телеметр"],
        "intents": ["diagnose", "analyze_data"],
        "modes": ["ask", "debug", "plan"],
        "risk": "read_only",
        "body": """## Process
Correlate signals. Prefer timelines. Separate symptoms vs causes.
""",
    },
    {
        "id": "slo-postmortem",
        "name": "SLO/SLI design and postmortem",
        "category": "sre",
        "summary": "Define SLOs and write blameless postmortems.",
        "include": ["slo", "sli", "postmortem", "постмортем"],
        "intents": ["document", "diagnose"],
        "modes": ["ask", "plan"],
        "risk": "read_only",
        "body": """## Process
SLI definition, SLO target, error budget. Postmortem: impact, timeline, root cause, actions.
""",
    },
    {
        "id": "safe-remediation",
        "name": "Safe remediation runbooks",
        "category": "sre",
        "summary": "Controlled remediations with approval and verification.",
        "include": ["remediation", "runbook", "исправь прод", "mitigat"],
        "intents": ["deploy", "diagnose"],
        "modes": ["plan", "agent"],
        "risk": "production_change",
        "body": """## Process
Read-only diagnosis first. Production changes require approval. Verify post-action. Rollback ready.
""",
    },
    {
        "id": "customer-support-escalation",
        "name": "Customer support escalation",
        "category": "sre",
        "summary": "Triage support issues and escalate with context.",
        "include": ["поддержк", "escalat", "тикет", "customer issue"],
        "intents": ["diagnose", "document"],
        "modes": ["ask", "plan"],
        "risk": "read_only",
        "body": """## Process
Capture repro, impact, urgency. Suggest safe replies. Escalate with evidence pack.
""",
    },
    {
        "id": "meeting-prep-summary",
        "name": "Meeting prep and transcript summary",
        "category": "team",
        "summary": "Prepare meetings; extract decisions and actions from transcripts.",
        "include": ["встреч", "meeting", "transcript", "созвон", "action items"],
        "intents": ["meeting", "document"],
        "modes": ["ask", "plan"],
        "risk": "read_only",
        "body": """## Process
Agenda, goals, prep notes. From transcript: decisions, owners, due dates. No invented commitments.
""",
    },
    {
        "id": "task-decomposition",
        "name": "Task decomposition and execution",
        "category": "team",
        "summary": "Break work into durable tasks with clear DoD.",
        "include": ["разбей задач", "decompos", "multitask", "раздели на задач"],
        "intents": ["plan", "implement"],
        "modes": ["plan", "multitask", "agent"],
        "risk": "read_only",
        "body": """## Process
Decompose into owned tasks with DoD. Prefer Multitask for parallel durable work.
""",
    },
    {
        "id": "document-writing",
        "name": "Document writing (DOCX/Markdown)",
        "category": "documents",
        "summary": "Produce structured documents via Hub doc tools.",
        "include": ["документ", "тз", "docx", "гост", "отчёт", "отчет"],
        "intents": ["document"],
        "required_tools": ["doc_create"],
        "modes": ["agent", "plan"],
        "risk": "write_reversible",
        "body": """## Process
Use doc_create for deliverables. Prefer structure over walls of text. Attach the file.
""",
    },
    {
        "id": "revision-loop",
        "name": "Revision loop",
        "category": "quality",
        "summary": "Iterate on artifacts from concrete feedback.",
        "include": ["доработ", "правк", "исправ", "переделай", "revision"],
        "intents": ["implement", "present", "document"],
        "modes": ["agent", "ask"],
        "risk": "write_reversible",
        "body": """## Process
Diff against previous artifact. Apply requested changes only. Regenerate file when needed.
""",
    },
]


def main() -> None:
    ROOT.mkdir(parents=True, exist_ok=True)
    for s in SKILLS:
        d = ROOT / s["id"]
        d.mkdir(parents=True, exist_ok=True)
        manifest = {
            "id": s["id"],
            "name": s["name"],
            "version": "1.0.0",
            "category": s["category"],
            "summary": s["summary"],
            "triggers": {"include": s.get("include", []), "exclude": s.get("exclude", [])},
            "intents": s.get("intents", []),
            "required_tools": s.get("required_tools", []),
            "optional_tools": s.get("optional_tools", []),
            "allowed_modes": s.get("modes", ["ask", "plan", "agent", "debug", "multitask"]),
            "risk_level": s.get("risk", "read_only"),
            "model_capabilities": ["tool_calling"],
            "context_budget_tokens": 3500,
            "dependencies": s.get("dependencies", []),
            "outputs": s.get("outputs", []),
            "trust_level": "first_party",
            "status": "approved",
            "license": "MIT",
            "owner": "ai-hub",
            "author": "ai-hub",
            "source": "first_party",
            "permissions": ["prompt"],
            "priority_sections": s.get("sections", ["Process", "Forbidden", "Bar", "QA"]),
        }
        (d / "manifest.yaml").write_text(
            yaml.safe_dump(manifest, allow_unicode=True, sort_keys=False),
            encoding="utf-8",
        )
        (d / "SKILL.md").write_text(s["body"].strip() + "\n", encoding="utf-8")
    print(f"wrote {len(SKILLS)} skills into {ROOT}")


if __name__ == "__main__":
    main()
