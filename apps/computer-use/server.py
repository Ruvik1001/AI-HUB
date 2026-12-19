#!/usr/bin/env python3
"""Opt-in loopback computer-use tools. Default off. Never bind a public interface.

Consent, allowlist, and a local secret are required. This process is not the Hub API.
"""

from __future__ import annotations

import argparse
import json
import os
import secrets
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

TOOLS = ("screenshot", "click", "move", "type", "key", "scroll", "list_windows")
DANGEROUS = frozenset({"click", "type", "key", "scroll"})


def _data_dir() -> Path:
    raw = os.getenv("AIHUB_COMPUTER_USE_DIR") or str(Path.home() / ".aihub" / "computer-use")
    path = Path(raw)
    path.mkdir(parents=True, exist_ok=True)
    return path


def _secret_path() -> Path:
    return _data_dir() / "secret.txt"


def _audit_path() -> Path:
    return _data_dir() / "audit.jsonl"


def ensure_secret() -> str:
    path = _secret_path()
    if path.is_file():
        val = path.read_text(encoding="utf-8").strip()
        if len(val) >= 16:
            return val
    val = secrets.token_urlsafe(32)
    path.write_text(val + "\n", encoding="utf-8")
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    return val


def audit(event: dict[str, Any]) -> None:
    event = {**event, "ts": time.time()}
    with _audit_path().open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(event, ensure_ascii=False) + "\n")


def _win32():
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    return ctypes, wintypes, user32


def list_windows() -> list[dict[str, Any]]:
    if sys.platform != "win32":
        return [{"title": "unsupported_platform", "platform": sys.platform}]
    ctypes, wintypes, user32 = _win32()
    out: list[dict[str, Any]] = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
    def _enum(hwnd, _lp):  # type: ignore[no-untyped-def]
        if not user32.IsWindowVisible(hwnd):
            return True
        length = user32.GetWindowTextLengthW(hwnd)
        if length <= 0:
            return True
        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buf, length + 1)
        title = buf.value.strip()
        if title:
            out.append({"hwnd": int(hwnd), "title": title[:200]})
        return True

    user32.EnumWindows(_enum, 0)
    return out[:80]


def _allowed(title_hint: str, allowlist: list[str]) -> bool:
    if not allowlist:
        return False
    needle = (title_hint or "").lower()
    if not needle:
        return False
    return any(item.lower() in needle or needle in item.lower() for item in allowlist)


def screenshot() -> dict[str, Any]:
    if sys.platform != "win32":
        return {"ok": False, "error": "unsupported_platform"}
    # Use PowerShell + System.Drawing via a fixed script; no user-controlled command text.
    import subprocess
    import tempfile

    dest = Path(tempfile.gettempdir()) / f"aihub-cu-{int(time.time())}.png"
    script = (
        "Add-Type -AssemblyName System.Windows.Forms,System.Drawing; "
        "$b=[System.Windows.Forms.Screen]::PrimaryScreen.Bounds; "
        "$bmp=New-Object System.Drawing.Bitmap $b.Width,$b.Height; "
        "$g=[System.Drawing.Graphics]::FromImage($bmp); "
        "$g.CopyFromScreen($b.Location,[System.Drawing.Point]::Empty,$b.Size); "
        f"$bmp.Save('{dest.as_posix()}'); $g.Dispose(); $bmp.Dispose()"
    )
    subprocess.run(  # noqa: S603
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
        check=False,
        capture_output=True,
        timeout=20,
    )
    if not dest.is_file():
        return {"ok": False, "error": "screenshot_failed"}
    data = dest.read_bytes()
    dest.unlink(missing_ok=True)
    import base64

    return {"ok": True, "mime": "image/png", "image_base64": base64.b64encode(data).decode("ascii")}


def move(x: int, y: int) -> dict[str, Any]:
    if sys.platform != "win32":
        return {"ok": False, "error": "unsupported_platform"}
    ctypes, _w, user32 = _win32()
    user32.SetCursorPos(int(x), int(y))
    return {"ok": True, "x": int(x), "y": int(y)}


def click(x: int, y: int, button: str = "left") -> dict[str, Any]:
    moved = move(x, y)
    if not moved.get("ok"):
        return moved
    ctypes, _w, user32 = _win32()
    down, up = (0x0002, 0x0004) if button != "right" else (0x0008, 0x0010)
    user32.mouse_event(down, 0, 0, 0, 0)
    user32.mouse_event(up, 0, 0, 0, 0)
    return {"ok": True, "x": int(x), "y": int(y), "button": button}


def type_text(text: str) -> dict[str, Any]:
    if sys.platform != "win32":
        return {"ok": False, "error": "unsupported_platform"}
    ctypes, wintypes, user32 = _win32()
    for ch in text[:2000]:
        vk = user32.VkKeyScanW(ord(ch))
        if vk == -1:
            continue
        user32.keybd_event(vk & 0xFF, 0, 0, 0)
        user32.keybd_event(vk & 0xFF, 0, 2, 0)
    return {"ok": True, "chars": min(len(text), 2000)}


def key_press(name: str) -> dict[str, Any]:
    mapping = {
        "enter": 0x0D,
        "tab": 0x09,
        "esc": 0x1B,
        "escape": 0x1B,
        "backspace": 0x08,
        "up": 0x26,
        "down": 0x28,
        "left": 0x25,
        "right": 0x27,
    }
    vk = mapping.get((name or "").lower())
    if vk is None:
        return {"ok": False, "error": "unsupported_key"}
    if sys.platform != "win32":
        return {"ok": False, "error": "unsupported_platform"}
    ctypes, _w, user32 = _win32()
    user32.keybd_event(vk, 0, 0, 0)
    user32.keybd_event(vk, 0, 2, 0)
    return {"ok": True, "key": name}


def scroll(delta: int) -> dict[str, Any]:
    if sys.platform != "win32":
        return {"ok": False, "error": "unsupported_platform"}
    ctypes, _w, user32 = _win32()
    user32.mouse_event(0x0800, 0, 0, int(delta), 0)
    return {"ok": True, "delta": int(delta)}


class Handler(BaseHTTPRequestHandler):
    secret = ""
    enabled = False
    allowlist: list[str] = []

    def log_message(self, fmt: str, *args: Any) -> None:  # noqa: A003
        sys.stderr.write("computer-use: " + (fmt % args) + "\n")

    def _json(self, code: int, body: dict[str, Any]) -> None:
        raw = json.dumps(body).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _auth_ok(self) -> bool:
        hdr = self.headers.get("Authorization") or ""
        token = hdr.removeprefix("Bearer ").strip()
        return bool(self.secret) and secrets.compare_digest(token, self.secret)

    def do_GET(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        if path == "/health":
            self._json(200, {"ok": True, "enabled": self.enabled, "bind": "loopback"})
            return
        if path == "/tools":
            self._json(200, {"tools": list(TOOLS), "enabled": self.enabled})
            return
        self._json(404, {"error": "not_found"})

    def do_POST(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        if path not in {"/call", "/mcp"}:
            self._json(404, {"error": "not_found"})
            return
        if not self.enabled:
            self._json(403, {"error": "computer_use_disabled"})
            return
        if not self._auth_ok():
            self._json(401, {"error": "unauthorized"})
            return
        length = int(self.headers.get("Content-Length") or "0")
        raw = self.rfile.read(max(0, min(length, 1_000_000)))
        try:
            body = json.loads(raw.decode("utf-8") or "{}")
        except json.JSONDecodeError:
            self._json(400, {"error": "invalid_json"})
            return
        if path == "/mcp":
            self._json(200, self._mcp(body))
            return
        tool = str(body.get("tool") or "")
        if tool not in TOOLS:
            self._json(400, {"error": "unknown_tool"})
            return
        window = str(body.get("window") or "")
        if tool != "list_windows" and not _allowed(window, self.allowlist):
            audit({"tool": tool, "denied": "allowlist", "window": window})
            self._json(403, {"error": "window_not_allowlisted"})
            return
        if tool in DANGEROUS and body.get("confirm") is not True:
            self._json(400, {"error": "confirm_required"})
            return
        args = body.get("args") if isinstance(body.get("args"), dict) else {}
        if tool == "list_windows":
            result = {"ok": True, "windows": list_windows()}
        elif tool == "screenshot":
            result = screenshot()
        elif tool == "move":
            result = move(int(args.get("x") or 0), int(args.get("y") or 0))
        elif tool == "click":
            result = click(int(args.get("x") or 0), int(args.get("y") or 0), str(args.get("button") or "left"))
        elif tool == "type":
            result = type_text(str(args.get("text") or ""))
        elif tool == "key":
            result = key_press(str(args.get("key") or ""))
        elif tool == "scroll":
            result = scroll(int(args.get("delta") or 0))
        else:
            result = {"ok": False, "error": "unknown_tool"}
        audit({"tool": tool, "window": window, "ok": bool(result.get("ok"))})
        self._json(200 if result.get("ok") else 400, result)

    def _mcp(self, body: dict[str, Any]) -> dict[str, Any]:
        req_id = body.get("id")
        method = str(body.get("method") or "")
        if method == "initialize":
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "protocolVersion": "2024-11-05",
                    "serverInfo": {"name": "aihub-computer-use", "version": "0.1.0"},
                    "capabilities": {"tools": {}},
                },
            }
        if method == "tools/list":
            tools = [
                {
                    "name": name,
                    "description": f"Local computer-use tool {name}",
                    "inputSchema": {"type": "object"},
                }
                for name in TOOLS
            ]
            return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": tools}}
        if method == "tools/call":
            params = body.get("params") if isinstance(body.get("params"), dict) else {}
            name = str(params.get("name") or "")
            args = params.get("arguments") if isinstance(params.get("arguments"), dict) else {}
            window = str(args.get("window") or "")
            if name not in TOOLS:
                return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": "unknown_tool"}}
            if name != "list_windows" and not _allowed(window, self.allowlist):
                audit({"tool": name, "denied": "allowlist", "window": window})
                return {"jsonrpc": "2.0", "id": req_id, "error": {"code": 403, "message": "window_not_allowlisted"}}
            if name in DANGEROUS and args.get("confirm") is not True:
                return {"jsonrpc": "2.0", "id": req_id, "error": {"code": 400, "message": "confirm_required"}}
            if name == "list_windows":
                result = {"ok": True, "windows": list_windows()}
            elif name == "screenshot":
                result = screenshot()
            elif name == "move":
                result = move(int(args.get("x") or 0), int(args.get("y") or 0))
            elif name == "click":
                result = click(int(args.get("x") or 0), int(args.get("y") or 0), str(args.get("button") or "left"))
            elif name == "type":
                result = type_text(str(args.get("text") or ""))
            elif name == "key":
                result = key_press(str(args.get("key") or ""))
            elif name == "scroll":
                result = scroll(int(args.get("delta") or 0))
            else:
                result = {"ok": False, "error": "unknown_tool"}
            audit({"tool": name, "window": window, "ok": bool(result.get("ok")), "mcp": True})
            return {"jsonrpc": "2.0", "id": req_id, "result": result}
        return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": "method_not_found"}}


def main() -> int:
    parser = argparse.ArgumentParser(description="AI-HUB local computer-use MCP (loopback)")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8742)
    parser.add_argument("--enable", action="store_true", help="Required. Default is off.")
    parser.add_argument("--allow", action="append", default=[], help="Allowlisted window title substring")
    args = parser.parse_args()
    if args.host not in {"127.0.0.1", "localhost", "::1"}:
        print("computer-use refuses non-loopback bind", file=sys.stderr)
        return 2
    Handler.secret = ensure_secret()
    Handler.enabled = bool(args.enable) or os.getenv("AIHUB_COMPUTER_USE", "").lower() in {
        "1",
        "true",
        "yes",
    }
    Handler.allowlist = list(args.allow)
    if Handler.enabled and not Handler.allowlist:
        print("computer-use enable requires --allow window titles", file=sys.stderr)
        return 2
    httpd = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"computer-use listening on http://{args.host}:{args.port} enabled={Handler.enabled}")
    httpd.serve_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
