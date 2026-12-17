from ai_hub_agents.approvals import is_dangerous_command, is_hard_banned
from ai_hub_agents.tool_parse import (
    extract_tool_calls_from_content,
    looks_like_tool_markup,
    strip_tool_markup,
)


def test_dsml_invoke_parsed():
    raw = (
        'DSML invoke name="ssh_run"\n'
        "parameter host is 203.0.113.10\n"
        "parameter command is docker ps -a\n"
    )
    calls = extract_tool_calls_from_content(raw)
    assert len(calls) == 1
    assert calls[0]["function"]["name"] == "ssh_run"
    assert "203.0.113.10" in calls[0]["function"]["arguments"]
    assert "docker ps" in calls[0]["function"]["arguments"]


def test_call_local_run_prose():
    raw = 'call local_run({"command": "ls -la"})'
    calls = extract_tool_calls_from_content(raw)
    assert len(calls) == 1
    assert calls[0]["function"]["name"] == "local_run"
    assert "ls -la" in calls[0]["function"]["arguments"]


def test_strip_markup():
    raw = 'hello DSML invoke name="ssh_run" parameter host is x parameter command is y'
    assert looks_like_tool_markup(raw)
    cleaned = strip_tool_markup(raw)
    assert "invoke" not in cleaned.lower() or "ssh_run" not in cleaned


def test_danger_classifier():
    assert is_dangerous_command("docker image prune -af")
    assert is_dangerous_command("docker rm -f aihub-team-api-1")
    assert is_dangerous_command("systemctl stop jenkins")
    assert not is_dangerous_command("docker ps -a")
    assert not is_dangerous_command("df -h /")
    assert is_hard_banned("rm -rf / ")
