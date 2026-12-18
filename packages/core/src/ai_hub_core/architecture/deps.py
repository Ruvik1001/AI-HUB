"""Import dependency matrix — domain packages must not depend upward or sideways illegally.

Direction (Prompt 10 / ADR-003):
  domain libs → only allowed peers + ai_hub_core
  application/entrypoints (apps/*) → compose packages
  adapters implement ports; domain does not import FastAPI / provider SDKs
"""

from __future__ import annotations

import ast
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

# Logical owner → package root (see docs/architecture/MODULE_OWNERSHIP.md)
PACKAGE_OWNERS: dict[str, str] = {
    "ai_hub_core": "Identity / Audit / Observability / shared ports",
    "ai_hub_projects": "Projects",
    "ai_hub_channels": "Conversations",
    "ai_hub_agents": "Agent Runtime + Tool Policy (native)",
    "ai_hub_llm": "Model Gateway",
    "ai_hub_mcp_manager": "MCP",
    "ai_hub_skills": "Skills",
    "ai_hub_tasks": "Tasks",
    "ai_hub_artifact_factory": "Artifacts",
    "ai_hub_integrations": "Integrations",
    "ai_hub_memory": "Memory",
    "ai_hub_ops": "Ops / Incidents",
    "ai_hub_privacy": "Privacy",
    "ai_hub_voice": "Voice",
}

# pkg → allowed dependency packages (besides stdlib / third-party)
ALLOWED_EDGES: dict[str, frozenset[str]] = {
    "ai_hub_core": frozenset(),
    "ai_hub_llm": frozenset({"ai_hub_core"}),
    "ai_hub_memory": frozenset({"ai_hub_core"}),
    "ai_hub_privacy": frozenset({"ai_hub_core"}),
    "ai_hub_projects": frozenset({"ai_hub_core"}),
    "ai_hub_tasks": frozenset({"ai_hub_core"}),
    "ai_hub_skills": frozenset({"ai_hub_core"}),
    "ai_hub_mcp_manager": frozenset({"ai_hub_core"}),
    "ai_hub_artifact_factory": frozenset({"ai_hub_core"}),
    "ai_hub_channels": frozenset({"ai_hub_core"}),
    "ai_hub_voice": frozenset({"ai_hub_core"}),
    "ai_hub_integrations": frozenset({"ai_hub_core", "ai_hub_tasks"}),
    "ai_hub_ops": frozenset({"ai_hub_core", "ai_hub_integrations"}),
    "ai_hub_agents": frozenset({"ai_hub_core", "ai_hub_artifact_factory", "ai_hub_skills"}),
}

# Modules that must not appear in domain package imports (except declared adapters).
# Note: `arq` may appear only inside ai_hub_tasks (queue adapter owned by Tasks) —
# other packages enqueue via TaskService facade, not ARQ directly.
FORBIDDEN_INFRA_IN_DOMAIN: frozenset[str] = frozenset(
    {
        "fastapi",
        "starlette",
        "aiogram",
        "openai",
        "anthropic",
        "litellm",
    }
)

# Packages treated as "domain libs" for infra ban (ORM/SQLAlchemy still transitional in some)
DOMAIN_PACKAGES: frozenset[str] = frozenset(ALLOWED_EDGES.keys())


@dataclass(frozen=True)
class ImportViolation:
    package: str
    dependency: str
    path: str
    kind: str  # edge | infra | cycle


def _repo_packages_root(start: Path | None = None) -> Path:
    here = start or Path(__file__).resolve()
    for parent in [here, *here.parents]:
        candidate = parent / "packages"
        if candidate.is_dir() and (candidate / "core").is_dir():
            return candidate
    raise FileNotFoundError("packages/ root not found from architecture.deps")


def scan_package_imports(packages_root: Path | None = None) -> dict[str, set[str]]:
    root = packages_root or _repo_packages_root()
    edges: dict[str, set[str]] = defaultdict(set)
    for pkg_dir in sorted(root.iterdir()):
        if not pkg_dir.is_dir():
            continue
        src_dirs = list(pkg_dir.glob("src/ai_hub_*"))
        if not src_dirs:
            continue
        pkg = src_dirs[0].name
        for path in src_dirs[0].rglob("*.py"):
            try:
                tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            except SyntaxError:
                continue
            for node in ast.walk(tree):
                names: list[str] = []
                if isinstance(node, ast.Import):
                    names = [n.name for n in node.names]
                elif isinstance(node, ast.ImportFrom) and node.module:
                    names = [node.module]
                for name in names:
                    top = name.split(".")[0]
                    if top.startswith("ai_hub_") and top != pkg:
                        edges[pkg].add(top)
    return dict(edges)


def scan_infra_imports(packages_root: Path | None = None) -> list[ImportViolation]:
    root = packages_root or _repo_packages_root()
    violations: list[ImportViolation] = []
    for pkg_dir in sorted(root.iterdir()):
        src_dirs = list(pkg_dir.glob("src/ai_hub_*"))
        if not src_dirs:
            continue
        pkg = src_dirs[0].name
        if pkg not in DOMAIN_PACKAGES:
            continue
        for path in src_dirs[0].rglob("*.py"):
            # Allow listed adapter/entry modules later; for now ban FastAPI etc. everywhere in packages
            try:
                tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            except SyntaxError:
                continue
            for node in ast.walk(tree):
                names: list[str] = []
                if isinstance(node, ast.Import):
                    names = [n.name for n in node.names]
                elif isinstance(node, ast.ImportFrom) and node.module:
                    names = [node.module]
                for name in names:
                    top = name.split(".")[0]
                    if top in FORBIDDEN_INFRA_IN_DOMAIN:
                        violations.append(
                            ImportViolation(
                                package=pkg,
                                dependency=top,
                                path=str(path.relative_to(root.parent)),
                                kind="infra",
                            )
                        )
                    if top == "arq" and pkg != "ai_hub_tasks":
                        violations.append(
                            ImportViolation(
                                package=pkg,
                                dependency="arq",
                                path=str(path.relative_to(root.parent)),
                                kind="infra",
                            )
                        )
    return violations


def _find_cycles(edges: dict[str, set[str]]) -> list[list[str]]:
    cycles: list[list[str]] = []
    visiting: set[str] = set()
    visited: set[str] = set()
    stack: list[str] = []

    def dfs(node: str) -> None:
        if node in visiting:
            if node in stack:
                i = stack.index(node)
                cycles.append(stack[i:] + [node])
            return
        if node in visited:
            return
        visiting.add(node)
        stack.append(node)
        for nxt in edges.get(node, ()):
            dfs(nxt)
        stack.pop()
        visiting.remove(node)
        visited.add(node)

    for n in sorted(edges):
        dfs(n)
    return cycles


def check_import_graph(packages_root: Path | None = None) -> list[ImportViolation]:
    root = packages_root or _repo_packages_root()
    edges = scan_package_imports(root)
    violations: list[ImportViolation] = []

    for pkg, deps in edges.items():
        allowed = ALLOWED_EDGES.get(pkg)
        if allowed is None:
            continue  # unknown package — apps not in this matrix
        for dep in sorted(deps):
            if dep not in allowed:
                violations.append(
                    ImportViolation(
                        package=pkg,
                        dependency=dep,
                        path=f"packages/{pkg}",
                        kind="edge",
                    )
                )

    for cycle in _find_cycles(edges):
        violations.append(
            ImportViolation(
                package=cycle[0],
                dependency=" -> ".join(cycle),
                path="packages/",
                kind="cycle",
            )
        )

    violations.extend(scan_infra_imports(root))
    return violations
