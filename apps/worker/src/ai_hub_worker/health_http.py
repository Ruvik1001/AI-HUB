"""Optional HTTP liveness for the worker process (independent of Redis TTL).

Enable with AIHUB_WORKER_HEALTH_PORT=<port>. Disabled when unset or 0.
"""

from __future__ import annotations

import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

_server: ThreadingHTTPServer | None = None
_thread: threading.Thread | None = None
_state: dict[str, Any] = {"ready": False, "role": None, "deployment_version": None}


def update_health_state(**kwargs: Any) -> None:
    _state.update({k: v for k, v in kwargs.items() if v is not None})


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:  # noqa: A003
        return

    def _json(self, code: int, body: dict[str, Any]) -> None:
        payload = json.dumps(body).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self) -> None:  # noqa: N802
        path = (self.path or "/").split("?", 1)[0]
        if path in {"/livez", "/health", "/"}:
            self._json(
                200,
                {
                    "status": "ok",
                    "service": "worker",
                    "role": _state.get("role"),
                    "deployment_version": _state.get("deployment_version"),
                },
            )
            return
        if path in {"/readyz", "/ready"}:
            ready = bool(_state.get("ready"))
            self._json(
                200 if ready else 503,
                {
                    "status": "ok" if ready else "not_ready",
                    "service": "worker",
                    "role": _state.get("role"),
                    "deployment_version": _state.get("deployment_version"),
                },
            )
            return
        self._json(404, {"status": "not_found", "service": "worker"})


def start_health_http(*, port: int | None = None, role: str | None = None) -> int | None:
    """Start background health server. Returns bound port or None if disabled."""
    global _server, _thread
    if _server is not None:
        return int(_server.server_address[1])
    raw = os.getenv("AIHUB_WORKER_HEALTH_PORT", "0") if port is None else str(port)
    try:
        p = int(raw)
    except ValueError:
        p = 0
    if p <= 0:
        return None
    update_health_state(role=role, ready=False)
    server = ThreadingHTTPServer(("0.0.0.0", p), _Handler)
    thread = threading.Thread(target=server.serve_forever, name="worker-health", daemon=True)
    thread.start()
    _server = server
    _thread = thread
    return int(server.server_address[1])


def stop_health_http() -> None:
    global _server, _thread
    if _server is not None:
        _server.shutdown()
        _server.server_close()
    _server = None
    _thread = None
