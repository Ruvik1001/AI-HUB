"""Architecture boundaries — dependency matrix, facades, contracts, worker roles."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest
from ai_hub_core.architecture.data_ownership import TABLE_OWNERS, allowed_accessor, owner_for
from ai_hub_core.architecture.deps import (
    ALLOWED_EDGES,
    check_import_graph,
    scan_package_imports,
)
from ai_hub_core.contracts import EVENT_SCHEMA_VERSION, EventEnvelope, assert_compatible
from ai_hub_core.contracts.compatibility import CompatibilityError
from ai_hub_core.ports import AuthzDecision, Principal
from ai_hub_core.ports.nulls import AllowAllAuthz, UnlimitedCost, WallClockTimeout
from ai_hub_core.tool_markup import extract_tool_calls_from_content, strip_tool_markup
from ai_hub_worker.roles import (
    ROLE_AGENT,
    ROLE_ARTIFACT,
    ROLE_SCHEDULER,
    cron_enabled,
    resolve_role,
    select_functions,
)

ROOT = Path(__file__).resolve().parents[1]
PACKAGES = ROOT / "packages"


def test_no_architecture_violations():
    violations = check_import_graph(PACKAGES)
    assert violations == [], f"violations: {violations}"


def test_llm_does_not_import_agents():
    edges = scan_package_imports(PACKAGES)
    assert "ai_hub_agents" not in edges.get("ai_hub_llm", set())


def test_allowed_edges_cover_known_packages():
    scanned = scan_package_imports(PACKAGES)
    for pkg in scanned:
        assert pkg in ALLOWED_EDGES, f"package {pkg} missing from ALLOWED_EDGES"


def test_domain_packages_have_api_facade():
    required = [
        "core",
        "llm",
        "agents",
        "projects",
        "channels",
        "mcp_manager",
        "skills",
        "tasks",
        "artifact_factory",
        "integrations",
        "memory",
    ]
    for name in required:
        api = list((PACKAGES / name).glob("src/ai_hub_*/api.py"))
        assert api, f"missing api.py facade for {name}"


def test_tool_markup_owned_by_core():
    raw = 'DSML invoke name="ssh_run"\nparameter host is 1.2.3.4\nparameter command is id\n'
    calls = extract_tool_calls_from_content(raw)
    assert calls and calls[0]["function"]["name"] == "ssh_run"
    assert "invoke" not in (strip_tool_markup(raw) or "").lower() or "ssh_run" not in (
        strip_tool_markup(raw) or ""
    )


def test_event_envelope_contract():
    ev = EventEnvelope(
        event_type="task.enqueue",
        tenant_id="hub-1",
        idempotency_key="k1",
        payload={"task_id": "t1"},
    )
    assert ev.schema_version == EVENT_SCHEMA_VERSION
    row = ev.to_outbox_row()
    assert row["hub_id"] == "hub-1"
    assert row["payload"]["schema_version"] == "1"
    assert_compatible("1", "1")
    with pytest.raises(CompatibilityError):
        assert_compatible("2", "1")


def test_policy_ports_null_adapters():
    authz = AllowAllAuthz()
    d = authz.authorize(Principal(tenant_id="h", user_id="u", role="member"), action="x")
    assert isinstance(d, AuthzDecision) and d.allowed
    cost = UnlimitedCost().check(tenant_id="h", project_id=None, estimated_units=1.0)
    assert cost.allowed
    budget = WallClockTimeout().start(total_seconds=5.0)
    assert budget.remaining_seconds == 5.0


def test_data_ownership_table():
    assert owner_for("tasks") == "ai_hub_tasks"
    assert owner_for("audit_logs") == "ai_hub_core"
    assert allowed_accessor("tasks", "ai_hub_tasks")
    assert not allowed_accessor("tasks", "ai_hub_llm")
    assert len(TABLE_OWNERS) >= 10


def test_worker_role_selection():
    def run_task(): ...
    def extract_memory(): ...
    def recover_stale_tasks(): ...

    assert resolve_role("agent") == ROLE_AGENT
    fns = select_functions([run_task, extract_memory, recover_stale_tasks], role=ROLE_ARTIFACT)
    assert [f.__name__ for f in fns] == ["run_task"]
    assert cron_enabled(role=ROLE_SCHEDULER) is True
    assert cron_enabled(role=ROLE_AGENT) is False


def test_facades_importable():
    import ai_hub_agents.api as agents_api
    import ai_hub_channels.api as channels_api
    import ai_hub_core.api as core_api
    import ai_hub_llm.api as llm_api
    import ai_hub_mcp_manager.api as mcp_api
    import ai_hub_memory.api as memory_api
    import ai_hub_projects.api as projects_api
    import ai_hub_skills.api as skills_api
    import ai_hub_tasks.api as tasks_api

    assert core_api.EventEnvelope is EventEnvelope
    assert llm_api.ModelRouter
    assert agents_api.AgentCatalog
    assert tasks_api.TaskService
    assert mcp_api.McpManager
    assert skills_api.SkillCatalog
    assert projects_api.ProjectService
    assert channels_api.ConversationService
    assert memory_api.MemoryService


def test_llm_router_source_uses_core_tool_markup():
    router = PACKAGES / "llm" / "src" / "ai_hub_llm" / "router.py"
    src = router.read_text(encoding="utf-8")
    assert "ai_hub_agents.tool_parse" not in src
    assert "ai_hub_core.tool_markup" in src
    # ensure no leftover agents import in llm package
    for path in (PACKAGES / "llm" / "src").rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module:
                assert not node.module.startswith("ai_hub_agents")
            if isinstance(node, ast.Import):
                for n in node.names:
                    assert not n.name.startswith("ai_hub_agents")
