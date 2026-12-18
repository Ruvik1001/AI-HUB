from __future__ import annotations

import json
import sys
from pathlib import Path

import typer

from ai_hub_local_bridge.auth import (
    bind_localhost_only,
    default_bridge_secret,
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

app = typer.Typer(help="AI Hub Local Workspace Bridge (typed FS — no host shell)")


@app.command()
def read(path: str, root: list[str] = typer.Option(..., "--root")) -> None:
    fs = LocalWorkspaceFS(root)
    typer.echo(fs.read(path))


@app.command()
def search(query: str, root: list[str] = typer.Option(..., "--root")) -> None:
    fs = LocalWorkspaceFS(root)
    typer.echo(json.dumps(fs.search(query), indent=2))


@app.command("mint-token")
def mint_token(
    scope: str = typer.Option("fs_read", "--scope"),
    ttl: int = typer.Option(900, "--ttl"),
    origin: str = typer.Option("vscode-extension", "--origin"),
) -> None:
    """Mint a short-lived scoped bridge token (lab/dev)."""
    tok = mint_bridge_token(secret=default_bridge_secret(), scope=scope, ttl_seconds=ttl, origin=origin)
    typer.echo(json.dumps({"token": tok.token, "expires_at": tok.expires_at, "scope": tok.scope}))


@app.command("serve-stdio")
def serve_stdio(
    root: list[str] = typer.Option(..., "--root"),
    require_token: bool = typer.Option(True, "--require-token/--no-require-token"),
) -> None:
    """Versioned JSON-lines FS bridge. No shell / no MCP tool execution.

    This is **not** a full MCP server. For Hub MCP use packages/mcp_manager.
    """
    fs = LocalWorkspaceFS(root)
    secret = default_bridge_secret()
    seen: set[str] = set()
    authed = not require_token

    def reply(msg_type: str, payload: dict) -> None:
        sys.stdout.buffer.write(encode_message(msg_type, payload))
        sys.stdout.buffer.flush()

    reply(
        "hello",
        {
            "protocol": PROTOCOL_VERSION,
            "roots": [str(Path(r).resolve()) for r in root],
            "capabilities": ["read_file", "search", "list_dir"],
            "shell": False,
            "mcp": False,
            "auth_required": require_token,
        },
    )

    for raw in sys.stdin.buffer:
        raw = raw.strip()
        if not raw:
            continue
        try:
            msg = decode_message(raw)
        except ProtocolError as exc:
            reply("error", {"code": exc.code, "message": str(exc)})
            continue

        mtype = msg["type"]
        payload = msg["payload"]

        if mtype == "ping":
            reply("result", {"pong": True})
            continue

        if mtype == "hello":
            token = str(payload.get("token") or "")
            if require_token:
                try:
                    verify_bridge_token(
                        token,
                        secret=secret,
                        expected_origin=str(payload.get("origin") or "vscode-extension"),
                        seen_nonces=seen,
                    )
                    authed = True
                    reply("result", {"authed": True})
                except PermissionError as exc:
                    authed = False
                    reply("error", {"code": str(exc), "message": "auth failed"})
            else:
                authed = True
                reply("result", {"authed": True})
            continue

        if require_token and not authed:
            reply("error", {"code": "not_authenticated", "message": "send hello with token first"})
            continue

        try:
            if mtype == "read_file":
                text = fs.read(str(payload.get("path") or ""), max_chars=int(payload.get("max_chars") or 8000))
                reply("result", {"text": text})
            elif mtype == "search":
                hits = fs.search(str(payload.get("query") or ""))
                reply("result", {"hits": hits})
            elif mtype == "list_dir":
                entries = fs.list_dir(str(payload.get("path") or "."))
                reply("result", {"entries": entries})
            else:
                reply("error", {"code": "unknown_type", "message": f"unsupported {mtype}"})
        except PermissionError as exc:
            reply("error", {"code": "permission_denied", "message": str(exc)})
        except OSError as exc:
            reply("error", {"code": "io_error", "message": str(exc)[:200]})


@app.command("check-bind")
def check_bind(host: str = typer.Option("127.0.0.1", "--host")) -> None:
    """Validate localhost-only bind policy (for future HTTP listener)."""
    bind_localhost_only(host)
    typer.echo(json.dumps({"ok": True, "host": host}))
