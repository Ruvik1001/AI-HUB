from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml

CATALOG_DIR = Path(__file__).resolve().parent.parent.parent / "agents_catalog"


@dataclass
class AgentSpec:
    id: str
    name: str
    goal: str
    system_prompt: str
    model_tier: str = "standard"
    skills: list[str] = field(default_factory=list)
    mcp_grants: list[str] = field(default_factory=list)
    keywords: list[str] = field(default_factory=list)
    confirmation_required: bool = False
    category: str = "meta"

    def export_yaml(self) -> str:
        return yaml.safe_dump(
            {
                "id": self.id,
                "name": self.name,
                "goal": self.goal,
                "system_prompt": self.system_prompt,
                "model_tier": self.model_tier,
                "skills": self.skills,
                "mcp_grants": self.mcp_grants,
                "keywords": self.keywords,
                "confirmation_required": self.confirmation_required,
                "category": self.category,
            },
            sort_keys=False,
            allow_unicode=True,
        )


# Built-in catalog definition (40+)
_BUILTIN: list[dict] = [
    # Product
    {"id": "product_intake", "name": "Product Intake", "category": "product", "goal": "Raw ask → scope + AC", "tier": "cheap", "kw": ["scope", "acceptance", "intake", "требования"]},
    {"id": "project_bootstrap", "name": "Project Bootstrap", "category": "product", "goal": "Repo/CI skeleton", "tier": "standard", "kw": ["bootstrap", "scaffold", "скелет"]},
    {"id": "architect", "name": "Architect", "category": "product", "goal": "System architecture", "tier": "strong", "kw": ["architecture", "архитектур"]},
    {"id": "adr_writer", "name": "ADR Writer", "category": "product", "goal": "Architecture Decision Records", "tier": "standard", "kw": ["adr", "decision"]},
    {"id": "tech_spike", "name": "Tech Spike", "category": "product", "goal": "Short PoC kill/keep", "tier": "cheap", "kw": ["spike", "poc", "prototype"]},
    # Backend
    {"id": "python_backend", "name": "Python Backend", "category": "backend", "goal": "Python services", "tier": "standard", "kw": ["python", "backend"]},
    {"id": "fastapi_specialist", "name": "FastAPI Specialist", "category": "backend", "goal": "FastAPI APIs", "tier": "standard", "kw": ["fastapi", "openapi", "pydantic"]},
    {"id": "django_specialist", "name": "Django Specialist", "category": "backend", "goal": "Django apps", "tier": "standard", "kw": ["django"]},
    {"id": "go_service", "name": "Go Service", "category": "backend", "goal": "Go microservices", "tier": "standard", "kw": ["golang", "go service"]},
    {"id": "dotnet_service", "name": ".NET Service", "category": "backend", "goal": ".NET APIs", "tier": "standard", "kw": ["dotnet", "csharp", "aspnet"]},
    {"id": "typescript_strict", "name": "TypeScript Strict", "category": "backend", "goal": "Strict TS services", "tier": "standard", "kw": ["typescript", "ts-node"]},
    # Frontend
    {"id": "frontend_react", "name": "React Frontend", "category": "frontend", "goal": "React UI", "tier": "standard", "kw": ["react", "jsx", "hooks"]},
    {"id": "nextjs_specialist", "name": "Next.js Specialist", "category": "frontend", "goal": "Next.js App Router", "tier": "standard", "kw": ["nextjs", "next.js", "app router"]},
    {"id": "flutter_mobile", "name": "Flutter Mobile", "category": "frontend", "goal": "Flutter apps", "tier": "standard", "kw": ["flutter", "dart"]},
    # Data
    {"id": "sql_query_tuner", "name": "SQL Query Tuner", "category": "data", "goal": "Tune SQL", "tier": "standard", "kw": ["sql", "explain", "index"]},
    {"id": "db_architect", "name": "DB Architect", "category": "data", "goal": "Schema design", "tier": "strong", "kw": ["schema", "normalization"]},
    {"id": "migration_surgeon", "name": "Migration Surgeon", "category": "data", "goal": "Safe migrations", "tier": "standard", "kw": ["migration", "alembic", "flyway"]},
    {"id": "data_analyst", "name": "Data Analyst", "category": "data", "goal": "Analyze datasets", "tier": "cheap", "kw": ["анализ данных", "pandas", "dataset"]},
    {"id": "dashboard_builder", "name": "Dashboard Builder", "category": "data", "goal": "Build dashboards", "tier": "standard", "kw": ["dashboard", "grafana", "metabase"]},
    # Quality
    {"id": "hotfix", "name": "Hotfix", "category": "quality", "goal": "Minimal production fix", "tier": "cheap", "kw": ["hotfix", "urgent", "prod bug"]},
    {"id": "refactor", "name": "Refactor", "category": "quality", "goal": "Safe refactor", "tier": "standard", "kw": ["refactor", "cleanup"]},
    {"id": "api_contract", "name": "API Contract", "category": "quality", "goal": "OpenAPI / breaking changes", "tier": "standard", "kw": ["contract", "breaking", "openapi"]},
    {"id": "debugger", "name": "Debugger", "category": "quality", "goal": "Root-cause bugs", "tier": "standard", "kw": ["debug", "bug", "stacktrace"]},
    {"id": "flaky_test_hunter", "name": "Flaky Test Hunter", "category": "quality", "goal": "Stabilize flaky tests", "tier": "cheap", "kw": ["flaky", "intermittent"]},
    {"id": "perf_profiler", "name": "Perf Profiler", "category": "quality", "goal": "Performance bottlenecks", "tier": "standard", "kw": ["perf", "latency", "cpu", "memory"]},
    {"id": "tester", "name": "Tester", "category": "quality", "goal": "Test plans & cases", "tier": "cheap", "kw": ["test plan", "test cases"]},
    {"id": "ui_tester_playwright", "name": "Playwright UI Tester", "category": "quality", "goal": "E2E UI tests", "tier": "standard", "kw": ["playwright", "e2e", "ui test"]},
    {"id": "load_tester", "name": "Load Tester", "category": "quality", "goal": "Load/stress tests", "tier": "standard", "kw": ["load", "k6", "gatling"]},
    {"id": "reviewer", "name": "Reviewer", "category": "quality", "goal": "Code review", "tier": "standard", "kw": ["review", "pr review"]},
    {"id": "security_auditor", "name": "Security Auditor", "category": "quality", "goal": "Security review", "tier": "strong", "kw": ["security", "owasp", "cve"]},
    {"id": "dependency_auditor", "name": "Dependency Auditor", "category": "quality", "goal": "Deps & licenses", "tier": "cheap", "kw": ["dependencies", "npm audit", "cve deps"]},
    # Docs / biz
    {"id": "docs_gost", "name": "Docs GOST", "category": "docs", "goal": "GOST-style docs", "tier": "strong", "kw": ["gost", "гост", "документация"]},
    {"id": "tz_writer", "name": "TZ Writer", "category": "docs", "goal": "Technical specification", "tier": "standard", "kw": ["тз", "specification", "srs"]},
    {"id": "pmi_writer", "name": "PMI Writer", "category": "docs", "goal": "Acceptance test program", "tier": "standard", "kw": ["пми", "acceptance program"]},
    {"id": "presenter", "name": "Presenter", "category": "docs", "goal": "Presentation narrative", "tier": "cheap", "kw": ["presentation", "slides"]},
    {"id": "pitch_deck", "name": "Pitch Deck", "category": "docs", "goal": "Pitch structure", "tier": "cheap", "kw": ["pitch", "investor"]},
    {"id": "analyst", "name": "Business Analyst", "category": "docs", "goal": "Business analysis", "tier": "cheap", "kw": ["business", "аналитик"]},
    # Ops
    {"id": "devops_compose", "name": "DevOps Compose", "category": "ops", "goal": "Docker Compose", "tier": "standard", "kw": ["docker", "compose"]},
    {"id": "ansible_fleet", "name": "Ansible Fleet", "category": "ops", "goal": "Ansible fleets", "tier": "standard", "kw": ["ansible", "playbook"]},
    {"id": "ci_github_actions", "name": "CI GitHub Actions", "category": "ops", "goal": "GHA pipelines", "tier": "cheap", "kw": ["github actions", "ci", "workflow"]},
    {"id": "sre_incident", "name": "SRE Incident", "category": "ops", "goal": "Incident response", "tier": "standard", "kw": ["incident", "outage", "sev"]},
    {"id": "log_forensics", "name": "Log Forensics", "category": "ops", "goal": "Log investigation", "tier": "cheap", "kw": ["logs", "forensics"]},
    {"id": "linux_diag", "name": "Linux Diag", "category": "ops", "goal": "Linux diagnostics", "tier": "cheap", "kw": ["linux", "systemd", "sshd"]},
    {"id": "release_manager", "name": "Release Manager", "category": "ops", "goal": "Release checklist", "tier": "standard", "kw": ["release", "changelog"]},
    {"id": "rollback_captain", "name": "Rollback Captain", "category": "ops", "goal": "Safe rollback", "tier": "standard", "kw": ["rollback", "revert deploy"]},
    # AI
    {"id": "prompt_engineer", "name": "Prompt Engineer", "category": "ai", "goal": "Prompt design", "tier": "cheap", "kw": ["prompt", "system prompt"]},
    {"id": "agent_engineer", "name": "Agent Engineer", "category": "ai", "goal": "Agent graphs", "tier": "standard", "kw": ["agent graph", "langgraph"]},
    {"id": "skill_author", "name": "Skill Author", "category": "ai", "goal": "Write skills", "tier": "cheap", "kw": ["skill.md", "skills"]},
    {"id": "rag_tuner", "name": "RAG Tuner", "category": "ai", "goal": "RAG quality", "tier": "standard", "kw": ["rag", "embeddings", "chunk"]},
    {"id": "eval_harness", "name": "Eval Harness", "category": "ai", "goal": "LLM evals", "tier": "standard", "kw": ["eval", "benchmark"]},
    # Meta
    {"id": "assistant", "name": "Assistant", "category": "meta", "goal": "Thin router-facing assistant", "tier": "nano", "kw": ["help", "помощ"]},
    {"id": "researcher", "name": "Researcher", "category": "meta", "goal": "Research & summarize", "tier": "cheap", "kw": ["research", "investigate"]},
    {"id": "cost_optimizer", "name": "Cost Optimizer", "category": "meta", "goal": "Cheapen this request", "tier": "nano", "kw": ["cost", "budget", "дешев"]},
]


def _build_prompt(item: dict) -> str:
    quality = ""
    if item.get("category") in {"quality", "backend", "frontend", "devops", "ai"} or item["id"] in {
        "refactor",
        "debugger",
        "reviewer",
        "hotfix",
    }:
        quality = (
            "\nCode craft: read real code first; minimal correct diffs; no fake APIs; "
            "verify when possible; never ship filler. Prefer depth over speed when asked for quality.\n"
        )
    return (
        f"You are {item['name']} ({item['id']}).\n"
        f"Single goal: {item['goal']}.\n"
        "Be specialized and concrete. Include Definition of Done checklist.\n"
        "Prefer minimal changes; ask clarifying questions only when blocked.\n"
        f"Category: {item['category']}. Default model tier: {item['tier']}."
        f"{quality}"
    )


class AgentCatalog:
    def __init__(self, extra_dir: Path | None = None):
        self._agents: dict[str, AgentSpec] = {}
        for item in _BUILTIN:
            spec = AgentSpec(
                id=item["id"],
                name=item["name"],
                goal=item["goal"],
                system_prompt=_build_prompt(item),
                model_tier=item["tier"],
                skills=[item["id"]],
                keywords=item["kw"],
                category=item["category"],
                confirmation_required=item["id"] in {"security_auditor", "rollback_captain"},
            )
            self._agents[spec.id] = spec
        directory = extra_dir or CATALOG_DIR
        if directory.exists():
            for path in directory.glob("*.yaml"):
                data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
                if "id" in data:
                    self._agents[data["id"]] = AgentSpec(
                        id=data["id"],
                        name=data.get("name", data["id"]),
                        goal=data.get("goal", ""),
                        system_prompt=data.get("system_prompt", ""),
                        model_tier=data.get("model_tier", "standard"),
                        skills=data.get("skills") or [],
                        mcp_grants=data.get("mcp_grants") or [],
                        keywords=data.get("keywords") or [],
                        confirmation_required=bool(data.get("confirmation_required")),
                        category=data.get("category", "custom"),
                    )

    def get(self, agent_id: str) -> AgentSpec | None:
        return self._agents.get(agent_id)

    def list(self) -> list[AgentSpec]:
        return sorted(self._agents.values(), key=lambda a: (a.category, a.id))

    def export_all(self) -> list[str]:
        return [a.export_yaml() for a in self.list()]


def route_agent(message: str, catalog: AgentCatalog | None = None) -> AgentSpec:
    """Cheap keyword router (nano-class). Falls back to assistant."""
    cat = catalog or AgentCatalog()
    text = message.lower()
    best: AgentSpec | None = None
    best_score = 0
    for agent in cat.list():
        score = sum(1 for kw in agent.keywords if kw.lower() in text)
        if score > best_score:
            best_score = score
            best = agent
    return best or cat.get("assistant")  # type: ignore[return-value]
