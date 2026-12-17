from ai_hub_agents.policy_engine import Decision, PolicyRequest, evaluate
from ai_hub_agents.ssh_tool import execute_tool_call


def test_default_deny_unknown_tool():
    r = evaluate(
        PolicyRequest(hub_id="h", user_id="u", role="owner", tool="rm_rf_everything")
    )
    assert r.decision == Decision.DENY


def test_viewer_denied_ssh():
    r = evaluate(
        PolicyRequest(
            hub_id="h",
            user_id="u",
            role="viewer",
            tool="ssh_run",
            command="docker ps",
            operator_mode=True,
        )
    )
    assert r.decision == Decision.DENY
    assert r.reason == "role_not_operator_eligible"


def test_operator_mode_does_not_bypass_viewer():
    out = execute_tool_call(
        "ssh_docker_ps",
        {"host": "127.0.0.1"},
        user_id="u",
        hub_id="h",
        role="viewer",
        operator_mode=True,
    )
    assert out["ok"] is False
    assert out.get("error") == "policy_denied"


def test_owner_structured_ssh_allowed_without_freeform():
    # Will fail host connect but must pass policy
    out = execute_tool_call(
        "ssh_docker_ps",
        {"host": "127.0.0.1"},
        user_id="u",
        hub_id="h",
        role="owner",
        operator_mode=False,
    )
    assert out.get("error") != "policy_denied"
    assert out.get("error") != "freeform_ssh_disabled"


def test_tenant_mismatch_still_evaluates_tool_deny():
    # Policy is hub-scoped via request; unknown tool denied regardless of hub spoof
    r = evaluate(
        PolicyRequest(hub_id="other-hub", user_id="u", role="owner", tool="shell_exec")
    )
    assert r.decision == Decision.DENY


def test_direct_policy_bypass_impossible_for_unknown():
    out = execute_tool_call(
        "evil_tool",
        {},
        user_id="u",
        hub_id="h",
        role="owner",
        operator_mode=True,
    )
    assert out["ok"] is False
    assert out["error"] == "policy_denied"
