from __future__ import annotations

import json
from pathlib import Path

import typer

from ai_hub_local_bridge.fs import LocalWorkspaceFS

app = typer.Typer(help="AI Hub Local Workspace Bridge")


@app.command()
def read(path: str, root: list[str] = typer.Option(..., "--root")) -> None:
    fs = LocalWorkspaceFS(root)
    typer.echo(fs.read(path))


@app.command()
def search(query: str, root: list[str] = typer.Option(..., "--root")) -> None:
    fs = LocalWorkspaceFS(root)
    typer.echo(json.dumps(fs.search(query), indent=2))


@app.command("serve-stdio")
def serve_stdio(root: list[str] = typer.Option(..., "--root")) -> None:
    """Minimal MCP-like stdio loop (JSON lines)."""
    fs = LocalWorkspaceFS(root)
    typer.echo(json.dumps({"ready": True, "roots": [str(Path(r).resolve()) for r in root]}))
    # Interactive loop left for MCP SDK wiring; print capability banner
    typer.echo(json.dumps({"tools": ["read_file", "search", "apply_patch"]}))
    _ = fs
