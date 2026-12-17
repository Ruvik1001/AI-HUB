from ai_hub_agents.orchestrator_limits import RunLimits, RunRecord


def test_run_record_caps():
    rec = RunRecord(limits=RunLimits(max_iterations=2, max_tool_calls=3, max_usd=0.5))
    assert rec.stop_reason() is None
    rec.bump_iteration()
    rec.bump_iteration()
    assert rec.stop_reason() == "max_iterations"
    rec2 = RunRecord(limits=RunLimits(max_tool_calls=1))
    rec2.bump_tools(1)
    assert rec2.stop_reason() == "max_tool_calls"
    rec3 = RunRecord(limits=RunLimits(max_usd=0.1))
    rec3.add_cost(0.2)
    assert rec3.stop_reason() == "max_budget"
