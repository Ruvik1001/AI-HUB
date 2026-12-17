"""Phase-plan orchestration helpers."""

from ai_hub_agents.phase_plan import (
    default_plan_for_urls,
    parse_plan_json,
    should_orchestrate,
)


def test_should_orchestrate_trivial_weather():
    assert not should_orchestrate("какая погода в Москве", depth_tier="nano")


def test_should_orchestrate_multi_url():
    msg = "Спланируй спринт http://a.example/tasks http://b.example/team http://c.example/history"
    assert should_orchestrate(msg)


def test_should_orchestrate_gost_doc():
    assert should_orchestrate("Сделай ГОСТ инструкцию", is_doc=True)


def test_parse_plan_json_and_clamp():
    raw = """```json
{"goal":"sprint","assemble_tier":"ultra","phases":[
  {"id":"f1","goal":"fetch a","tier":"cheap","tools":["web_fetch","gost_docx"]}
]}
```"""
    plan = parse_plan_json(raw, fallback_goal="x")
    assert plan is not None
    assert plan.assemble_tier == "standard"  # clamped
    assert plan.phases[0].tools == ["web_fetch", "doc_create"]


def test_default_plan_for_urls():
    plan = default_plan_for_urls("do it", ["https://a.test", "https://b.test"])
    assert len(plan.phases) == 3
    assert plan.phases[-1].id == "synthesize"
