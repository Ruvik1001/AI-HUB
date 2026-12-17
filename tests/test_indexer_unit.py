from ai_hub_projects.indexer import _git_host_allowed, clone_and_analyze


def test_host_allowlist():
    ok, host = _git_host_allowed("https://github.com/org/repo.git")
    assert ok is True
    assert host == "github.com"
    bad, err = _git_host_allowed("https://evil.example/r.git")
    assert bad is False
    assert "host_not_allowlisted" in err


def test_clone_denied_without_allowlist():
    out = clone_and_analyze("https://evil.example/r.git")
    assert out["ok"] is False
    assert out["status"] == "denied"
