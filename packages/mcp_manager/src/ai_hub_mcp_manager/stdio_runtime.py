"""Minimal MCP STDIO JSON-RPC client (initialize + tools/list + tools/call)."""

from __future__ import annotations

import json
import os
import subprocess
import threading
import time
from typing import Any


class McpStdioError(RuntimeError):
    pass


class McpStdioSession:
    def __init__(self, command: str, args: list[str] | None = None, *, env: dict[str, str] | None = None):
        self.command = command
        self.args = args or []
        self.env = env
        self._proc: subprocess.Popen[str] | None = None
        self._id = 0
        self._lock = threading.Lock()

    def start(self, *, timeout: float = 15.0) -> dict[str, Any]:
        if not self.command:
            raise McpStdioError("missing_command")
        # Isolation: scrub secrets from child env by default
        child_env = {k: v for k, v in os.environ.items() if not k.upper().endswith(("_KEY", "_SECRET", "_TOKEN", "PASSWORD"))}
        if self.env:
            child_env.update(self.env)
        self._proc = subprocess.Popen(
            [self.command, *self.args],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            env=child_env,
            bufsize=1,
        )
        return self.request(
            "initialize",
            {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": "ai-hub", "version": "0.1.0"},
            },
            timeout=timeout,
        )

    def request(self, method: str, params: dict[str, Any] | None = None, *, timeout: float = 30.0) -> dict[str, Any]:
        if not self._proc or not self._proc.stdin or not self._proc.stdout:
            raise McpStdioError("session_not_started")
        with self._lock:
            self._id += 1
            msg_id = self._id
            payload = {"jsonrpc": "2.0", "id": msg_id, "method": method, "params": params or {}}
            line = json.dumps(payload, ensure_ascii=False)
            self._proc.stdin.write(line + "\n")
            self._proc.stdin.flush()
            deadline = time.time() + timeout
            while time.time() < deadline:
                if self._proc.poll() is not None:
                    err = (self._proc.stderr.read() if self._proc.stderr else "") or "process_exited"
                    raise McpStdioError(f"mcp_process_exited:{err[:500]}")
                # Non-blocking-ish readline with timeout via poll loop
                ready = self._proc.stdout.readline()
                if not ready:
                    time.sleep(0.05)
                    continue
                try:
                    data = json.loads(ready)
                except json.JSONDecodeError:
                    continue
                if data.get("id") != msg_id:
                    continue
                if "error" in data:
                    raise McpStdioError(str(data["error"]))
                return data.get("result") if isinstance(data.get("result"), dict) else {"result": data.get("result")}
            raise McpStdioError("mcp_request_timeout")

    def list_tools(self, *, timeout: float = 30.0) -> list[dict[str, Any]]:
        result = self.request("tools/list", {}, timeout=timeout)
        tools = result.get("tools") if isinstance(result, dict) else None
        return list(tools) if isinstance(tools, list) else []

    def call_tool(self, name: str, arguments: dict[str, Any], *, timeout: float = 60.0) -> dict[str, Any]:
        return self.request(
            "tools/call",
            {"name": name, "arguments": arguments},
            timeout=timeout,
        )

    def close(self) -> None:
        if not self._proc:
            return
        try:
            self._proc.terminate()
            self._proc.wait(timeout=3)
        except Exception:  # noqa: BLE001
            try:
                self._proc.kill()
            except Exception:  # noqa: BLE001
                pass
        self._proc = None


def run_stdio_tool(
    *,
    command: str,
    args: list[str] | None,
    tool: str,
    arguments: dict[str, Any],
    timeout: float = 60.0,
) -> dict[str, Any]:
    session = McpStdioSession(command, args)
    try:
        init = session.start(timeout=min(15.0, timeout))
        # Some servers expect notifications/initialized
        try:
            session.request("notifications/initialized", {})
        except McpStdioError:
            pass
        out = session.call_tool(tool, arguments, timeout=timeout)
        return {
            "status": "ok",
            "runtime": "stdio",
            "tool": tool,
            "initialize": {"serverInfo": (init or {}).get("serverInfo")},
            "result": out,
        }
    except McpStdioError as exc:
        return {
            "status": "error",
            "runtime": "stdio",
            "tool": tool,
            "error": str(exc),
        }
    finally:
        session.close()
