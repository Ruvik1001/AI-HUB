from ai_hub_core.redis_store import get_redis, reset_redis_client


def test_redis_retries_after_failure(monkeypatch):
    reset_redis_client()
    monkeypatch.setenv("REDIS_URL", "redis://127.0.0.1:1/0")
    assert get_redis() is None
    # Permanent fail-cache must NOT stick forever — next probe after backoff
    import ai_hub_core.redis_store as rs

    assert rs._next_probe_at > 0
    # Force immediate retry window
    rs._next_probe_at = 0
    assert get_redis() is None  # still down, but did attempt
    reset_redis_client()


def test_redis_recovers_after_backoff(monkeypatch):
    """Simulate down → backoff → successful reconnect."""
    reset_redis_client()
    import ai_hub_core.redis_store as rs

    class _Fake:
        def ping(self):
            return True

    calls = {"n": 0}

    def fake_from_url(*_a, **_k):
        calls["n"] += 1
        if calls["n"] == 1:
            raise ConnectionError("down")
        return _Fake()

    class _Mod:
        class Redis:
            from_url = staticmethod(fake_from_url)

    monkeypatch.setitem(__import__("sys").modules, "redis", _Mod())
    monkeypatch.setenv("REDIS_URL", "redis://127.0.0.1:6379/0")
    assert get_redis() is None
    assert rs._next_probe_at > 0
    rs._next_probe_at = 0
    client = get_redis()
    assert client is not None
    assert calls["n"] >= 2
    reset_redis_client()
