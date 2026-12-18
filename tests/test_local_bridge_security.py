"""Local-bridge protocol, auth, path boundary — no host shell path."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from ai_hub_local_bridge.auth import (
    bind_localhost_only,
    mint_bridge_token,
    verify_bridge_token,
)
from ai_hub_local_bridge.fs import LocalWorkspaceFS
from ai_hub_local_bridge.protocol import (
    PROTOCOL_VERSION,
    ProtocolError,
    decode_message,
    encode_message,
)


def test_protocol_rejects_unknown_type():
    with pytest.raises(ProtocolError) as ei:
        encode_message("shell_exec", {"cmd": "rm -rf /"})
    assert ei.value.code == "unknown_type"


def test_protocol_rejects_version_mismatch():
    raw = json.dumps({"v": 99, "type": "ping", "payload": {}}).encode()
    with pytest.raises(ProtocolError) as ei:
        decode_message(raw)
    assert ei.value.code == "version_mismatch"


def test_protocol_size_limit():
    huge = {"x": "y" * 2_000_000}
    with pytest.raises(ProtocolError):
        encode_message("result", huge)


def test_bridge_token_roundtrip_and_replay():
    secret = "x" * 32
    tok = mint_bridge_token(secret=secret, scope="fs_read", origin="vscode-extension")
    seen: set[str] = set()
    verified = verify_bridge_token(
        tok.token,
        secret=secret,
        expected_origin="vscode-extension",
        required_scope="fs_read",
        seen_nonces=seen,
    )
    assert verified.scope == "fs_read"
    with pytest.raises(PermissionError, match="replay"):
        verify_bridge_token(
            tok.token,
            secret=secret,
            expected_origin="vscode-extension",
            seen_nonces=seen,
        )


def test_bridge_token_origin_and_expiry():
    secret = "y" * 32
    tok = mint_bridge_token(secret=secret, ttl_seconds=60, origin="vscode-extension")
    with pytest.raises(PermissionError, match="origin"):
        verify_bridge_token(tok.token, secret=secret, expected_origin="evil")
    with pytest.raises(PermissionError, match="expired"):
        verify_bridge_token(tok.token, secret=secret, now=tok.expires_at + 10)


def test_localhost_bind_only():
    bind_localhost_only("127.0.0.1")
    with pytest.raises(PermissionError):
        bind_localhost_only("0.0.0.0")


def test_fs_blocks_traversal_and_env(tmp_path: Path):
    root = tmp_path / "ws"
    root.mkdir()
    (root / "ok.txt").write_text("hello", encoding="utf-8")
    (root / ".env").write_text("SECRET=1", encoding="utf-8")
    fs = LocalWorkspaceFS([str(root)])
    assert "hello" in fs.read("ok.txt")
    with pytest.raises(PermissionError):
        fs.read(".env")
    with pytest.raises(PermissionError):
        fs.read("../ok.txt")
    with pytest.raises(PermissionError):
        LocalWorkspaceFS([r"\\server\share"])


def test_fs_unc_path_blocked(tmp_path: Path):
    fs = LocalWorkspaceFS([str(tmp_path)])
    with pytest.raises(PermissionError):
        fs.read(r"\\server\share\file")


def test_hello_message_declares_no_shell():
    raw = encode_message(
        "hello",
        {
            "protocol": PROTOCOL_VERSION,
            "shell": False,
            "mcp": False,
            "capabilities": ["read_file", "search", "list_dir"],
        },
    )
    msg = decode_message(raw)
    assert msg["payload"]["shell"] is False
    assert msg["payload"]["mcp"] is False
