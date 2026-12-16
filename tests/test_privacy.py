from pathlib import Path

from ai_hub_privacy.redaction import is_path_allowed, redact_secrets


def test_redact_api_key():
    text = "OPENAI_API_KEY=sk-abcdefghijklmnopqrstuvwxyz123456"
    assert "[REDACTED]" in redact_secrets(text)
    assert "sk-abcdefghijklmnopqrstuvwxyz123456" not in redact_secrets(text)


def test_env_path_blocked(tmp_path: Path):
    root = tmp_path
    env = root / ".env"
    env.write_text("SECRET=1")
    assert is_path_allowed(env, [str(root)]) is False
    ok = root / "src" / "main.py"
    ok.parent.mkdir()
    ok.write_text("print(1)")
    assert is_path_allowed(ok, [str(root)]) is True


def test_outside_root_blocked(tmp_path: Path):
    root = tmp_path / "proj"
    root.mkdir()
    other = tmp_path / "other" / "file.py"
    other.parent.mkdir()
    other.write_text("x")
    assert is_path_allowed(other, [str(root)]) is False
