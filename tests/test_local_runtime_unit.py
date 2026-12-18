"""Unit tests: process policy, auth, config bind, capability honesty."""

from __future__ import annotations

import pytest
from ai_hub_local_runtime.auth import ensure_secret, mint_token, verify_token
from ai_hub_local_runtime.config import RuntimeConfig
from ai_hub_local_runtime.lifecycle import ProcessLock, SingletonError
from ai_hub_local_runtime.process_manager import (
    ProcessPolicyError,
    resolve_executable,
    validate_argv,
)


def test_refuse_non_loopback_bind():
    cfg = RuntimeConfig(host="0.0.0.0")
    with pytest.raises(ValueError, match="non-loopback"):
        cfg.validate_bind()


def test_loopback_bind_ok():
    RuntimeConfig(host="127.0.0.1").validate_bind()


def test_process_rejects_shell_metachar():
    with pytest.raises(ProcessPolicyError, match="forbidden_shell"):
        validate_argv("ollama", ["serve; rm -rf /"])


def test_process_rejects_unknown_binary(tmp_path):
    evil = tmp_path / "evil.exe"
    evil.write_text("x", encoding="utf-8")
    with pytest.raises(ProcessPolicyError, match="not_allowlisted"):
        resolve_executable(str(evil))


def test_process_rejects_unknown_flag():
    with pytest.raises(ProcessPolicyError, match="arg_not_allowlisted"):
        validate_argv("llama-server", ["-m", "model.gguf", "--malicious-flag"])


def test_ollama_serve_args_ok():
    validate_argv("ollama", ["serve"])


def test_auth_token_roundtrip(tmp_path):
    secret = ensure_secret(None, persist_path=str(tmp_path / "secret.txt"))
    assert len(secret) >= 16
    tok = mint_token(secret=secret, origin="vscode-extension")
    back = verify_token(tok.token, secret=secret)
    assert back.scope == "inference"
    with pytest.raises(PermissionError):
        verify_token(tok.token, secret="wrong-secret-value!!")


def test_singleton_lock(tmp_path):
    lock_path = tmp_path / "runtime.lock"
    a = ProcessLock(lock_path)
    a.acquire()
    b = ProcessLock(lock_path)
    with pytest.raises(SingletonError):
        b.acquire()
    a.release()
    b.acquire()
    b.release()
