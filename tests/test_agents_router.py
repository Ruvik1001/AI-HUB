from ai_hub_agents.catalog import AgentCatalog, route_agent


def test_catalog_has_40_plus():
    cat = AgentCatalog()
    assert len(cat.list()) >= 40


def test_route_fastapi_vs_hotfix():
    cat = AgentCatalog()
    a = route_agent("Please help with FastAPI OpenAPI pydantic endpoint", cat)
    assert a.id == "fastapi_specialist"
    b = route_agent("urgent hotfix for prod bug", cat)
    assert b.id == "hotfix"


def test_export_yaml():
    agent = AgentCatalog().get("architect")
    assert agent is not None
    yaml_text = agent.export_yaml()
    assert "architect" in yaml_text
    assert "system_prompt" in yaml_text
