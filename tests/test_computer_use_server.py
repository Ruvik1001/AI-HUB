"""Local computer-use server policy (no live desktop required)."""

from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SERVER = ROOT / "apps" / "computer-use" / "server.py"


def _load():
    spec = importlib.util.spec_from_file_location("computer_use_server", SERVER)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_allowlist_and_tools():
    mod = _load()
    assert "screenshot" in mod.TOOLS
    assert mod._allowed("Untitled - Notepad", ["Notepad"]) is True
    assert mod._allowed("Calculator", ["Notepad"]) is False
    assert mod._allowed("Notepad", []) is False


def test_mcp_tools_list_shape():
    mod = _load()
    handler = mod.Handler
    inst = handler.__new__(handler)
    inst.allowlist = ["Notepad"]
    listed = inst._mcp({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    names = [t["name"] for t in listed["result"]["tools"]]
    assert "screenshot" in names
    denied = inst._mcp(
        {
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": {"name": "click", "arguments": {"window": "Calculator", "confirm": True}},
        }
    )
    assert denied["error"]["message"] == "window_not_allowlisted"


def test_non_loopback_refused(monkeypatch):
    mod = _load()
    monkeypatch.setattr(
        "sys.argv",
        ["server.py", "--host", "0.0.0.0", "--enable", "--allow", "Notepad"],
    )
    assert mod.main() == 2
