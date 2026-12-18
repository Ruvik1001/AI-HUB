"""Officially supported fixture inference engine — real HTTP process for tests.

Not a mock of Runtime: this is a minimal OpenAI-compatible server subprocess
that adapters talk to over the network, same control path as Ollama/llama-server.
"""

from __future__ import annotations

import argparse
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import urlparse


FIXTURE_MODEL = "fixture-tiny"


class _Handler(BaseHTTPRequestHandler):
    server_version = "AIHubFixtureEngine/0.1"

    def log_message(self, fmt: str, *args: Any) -> None:  # noqa: A003
        return  # keep test output clean

    def _read_json(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0:
            return {}
        if length > 1_000_000:
            self.send_error(413, "payload too large")
            return {}
        raw = self.rfile.read(length)
        try:
            data = json.loads(raw.decode("utf-8"))
        except json.JSONDecodeError:
            self.send_error(400, "invalid json")
            return {}
        return data if isinstance(data, dict) else {}

    def _send(self, code: int, body: dict[str, Any] | list[Any]) -> None:
        payload = json.dumps(body).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        if path in {"/health", "/v1/health"}:
            self._send(200, {"ok": True, "engine": "fixture", "model": FIXTURE_MODEL})
            return
        if path in {"/v1/models", "/api/tags"}:
            self._send(
                200,
                {
                    "object": "list",
                    "data": [{"id": FIXTURE_MODEL, "object": "model", "owned_by": "fixture"}],
                },
            )
            return
        self.send_error(404)

    def do_POST(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        data = self._read_json()
        if path in {"/v1/chat/completions", "/api/chat"}:
            stream = bool(data.get("stream"))
            content = "fixture-engine-ok"
            if stream:
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.end_headers()
                chunk = {
                    "id": "chatcmpl-fixture",
                    "object": "chat.completion.chunk",
                    "choices": [{"index": 0, "delta": {"content": content}, "finish_reason": None}],
                }
                self.wfile.write(f"data: {json.dumps(chunk)}\n\n".encode("utf-8"))
                done = {
                    "id": "chatcmpl-fixture",
                    "object": "chat.completion.chunk",
                    "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}],
                }
                self.wfile.write(f"data: {json.dumps(done)}\n\n".encode("utf-8"))
                self.wfile.write(b"data: [DONE]\n\n")
                return
            self._send(
                200,
                {
                    "id": "chatcmpl-fixture",
                    "object": "chat.completion",
                    "model": data.get("model") or FIXTURE_MODEL,
                    "choices": [
                        {
                            "index": 0,
                            "message": {"role": "assistant", "content": content},
                            "finish_reason": "stop",
                        }
                    ],
                    "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
                },
            )
            return
        self.send_error(404)


def serve(host: str = "127.0.0.1", port: int = 18741) -> None:
    httpd = ThreadingHTTPServer((host, port), _Handler)
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    try:
        t.join()
    except KeyboardInterrupt:
        httpd.shutdown()


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description="AI-HUB fixture OpenAI-compatible engine")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=18741)
    # --token accepted for argv allowlist symmetry; fixture does not require auth
    p.add_argument("--token", default="")
    args = p.parse_args(argv)
    if args.host not in {"127.0.0.1", "localhost", "::1"}:
        raise SystemExit("fixture engine refuses non-loopback bind")
    serve(host=args.host, port=args.port)


if __name__ == "__main__":
    main()
