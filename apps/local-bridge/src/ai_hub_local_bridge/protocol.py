"""Versioned, typed, size-limited extension ↔ bridge JSON protocol."""

from __future__ import annotations

import json
from typing import Any

PROTOCOL_VERSION = 1
MAX_MESSAGE_BYTES = 1_000_000
MAX_PATH_CHARS = 4096

ALLOWED_TYPES = frozenset(
    {
        "hello",
        "ping",
        "read_file",
        "search",
        "list_dir",
        "apply_staging_meta",
        "error",
        "result",
    }
)


class ProtocolError(ValueError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def encode_message(msg_type: str, payload: dict[str, Any] | None = None) -> bytes:
    if msg_type not in ALLOWED_TYPES:
        raise ProtocolError("unknown_type", f"unknown message type {msg_type!r}")
    body = {"v": PROTOCOL_VERSION, "type": msg_type, "payload": payload or {}}
    raw = json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    if len(raw) > MAX_MESSAGE_BYTES:
        raise ProtocolError("message_too_large", "message exceeds size limit")
    return raw + b"\n"


def decode_message(line: bytes | str) -> dict[str, Any]:
    if isinstance(line, str):
        raw = line.encode("utf-8")
    else:
        raw = line
    if len(raw) > MAX_MESSAGE_BYTES:
        raise ProtocolError("message_too_large", "message exceeds size limit")
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ProtocolError("invalid_json", "invalid JSON") from exc
    if not isinstance(data, dict):
        raise ProtocolError("invalid_shape", "message must be object")
    ver = data.get("v")
    if ver != PROTOCOL_VERSION:
        raise ProtocolError("version_mismatch", f"unsupported protocol version {ver!r}")
    msg_type = data.get("type")
    if msg_type not in ALLOWED_TYPES:
        raise ProtocolError("unknown_type", f"unknown message type {msg_type!r}")
    payload = data.get("payload")
    if payload is None:
        payload = {}
    if not isinstance(payload, dict):
        raise ProtocolError("invalid_payload", "payload must be object")
    return {"v": ver, "type": msg_type, "payload": payload}
