"""In-memory job queue for VS Code / local PC bridge agents."""

from __future__ import annotations

import threading
import time
import uuid
from dataclasses import dataclass, field


@dataclass
class LocalJob:
    id: str
    user_id: str
    hub_id: str
    tool: str
    args: dict
    created_at: float = field(default_factory=time.time)
    status: str = "pending"  # pending|running|done|error|timeout
    result: dict | None = None


_LOCK = threading.Lock()
_JOBS: dict[str, LocalJob] = {}
_BY_USER: dict[str, list[str]] = {}
# last poll heartbeat from devices
_DEVICES: dict[str, float] = {}
_DEVICE_META: dict[str, dict] = {}


def device_online(user_id: str, ttl: float = 45.0) -> bool:
    with _LOCK:
        ts = _DEVICES.get(user_id)
    return bool(ts and (time.time() - ts) < ttl)


def device_info(user_id: str) -> dict | None:
    with _LOCK:
        meta = _DEVICE_META.get(user_id)
        ts = _DEVICES.get(user_id)
    if not meta:
        return None
    out = dict(meta)
    if ts:
        out["last_seen"] = ts
        out["online"] = (time.time() - ts) < 45.0
    return out


def heartbeat(user_id: str, meta: dict | None = None) -> None:
    with _LOCK:
        _DEVICES[user_id] = time.time()
        if isinstance(meta, dict) and meta:
            # Keep only compact, non-secret fields from the extension
            allowed = {
                "os",
                "platform",
                "arch",
                "release",
                "shell",
                "shell_kind",
                "hostname",
                "home",
                "workspace",
                "path_sep",
                "extension",
            }
            cleaned = {k: meta[k] for k in allowed if k in meta and meta[k] is not None}
            if cleaned:
                _DEVICE_META[user_id] = cleaned


def enqueue(*, user_id: str, hub_id: str, tool: str, args: dict) -> LocalJob:
    job = LocalJob(
        id=str(uuid.uuid4()),
        user_id=user_id,
        hub_id=hub_id,
        tool=tool,
        args=args or {},
    )
    with _LOCK:
        _JOBS[job.id] = job
        _BY_USER.setdefault(user_id, []).append(job.id)
    return job


def claim_next(user_id: str) -> LocalJob | None:
    heartbeat(user_id)
    with _LOCK:
        for jid in list(_BY_USER.get(user_id, [])):
            job = _JOBS.get(jid)
            if job and job.status == "pending":
                job.status = "running"
                return job
    return None


def complete(job_id: str, result: dict, *, ok: bool = True) -> LocalJob | None:
    with _LOCK:
        job = _JOBS.get(job_id)
        if not job:
            return None
        job.status = "done" if ok else "error"
        job.result = result
        return job


def wait_result(job_id: str, timeout: float = 60.0) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        with _LOCK:
            job = _JOBS.get(job_id)
            if not job:
                return {"ok": False, "error": "job not found"}
            if job.status in {"done", "error"}:
                return job.result or {"ok": False, "error": "empty result"}
        time.sleep(0.35)
    with _LOCK:
        job = _JOBS.get(job_id)
        if job and job.status == "running":
            job.status = "timeout"
    return {"ok": False, "error": f"local bridge timeout after {timeout:.0f}s — is VS Code extension polling?"}


DEVICE_DELIVER_SPEC = {
    "type": "function",
    "function": {
        "name": "device_deliver",
        "description": (
            "Push a result to the user's online VS Code / PC bridge: notification + optional "
            "file write. Use when user asks «пришли на комп», «сохрани на устройство», "
            "«отправь в VS Code». Requires bridge online."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": "Short notification title"},
                "text": {"type": "string", "description": "Body / content to show or save"},
                "path": {
                    "type": "string",
                    "description": "Optional workspace-relative path to write text/content",
                },
                "file_id": {
                    "type": "string",
                    "description": "Optional Hub file_id to download onto the PC (needs path)",
                },
            },
            "required": ["text"],
        },
    },
}

LOCAL_TOOL_SPECS = [
    {
        "type": "function",
        "function": {
            "name": "local_read",
            "description": (
                "Read a file on the user's PC via VS Code / local bridge. "
                "Requires the AI Hub VS Code extension online."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Absolute or workspace-relative path"},
                    "max_chars": {"type": "integer"},
                },
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "local_write",
            "description": "Write/create a file on the user's PC via VS Code bridge (workspace only).",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "content": {"type": "string"},
                },
                "required": ["path", "content"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "local_list",
            "description": "List directory on the user's PC via VS Code bridge.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Directory path (default workspace root)"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "local_run",
            "description": (
                "Run a shell command on the user's PC via VS Code bridge "
                "(cwd=workspace). Shell is OS-native: PowerShell on Windows, bash on Linux/Ubuntu. "
                "Match command syntax to device.os from bridge status. Prefer builds/tests/git."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "command": {"type": "string"},
                    "timeout_sec": {"type": "integer"},
                },
                "required": ["command"],
            },
        },
    },
]


def run_local_tool(
    name: str,
    arguments: dict,
    *,
    user_id: str,
    hub_id: str,
) -> dict:
    if name not in {"local_read", "local_write", "local_list", "local_run", "device_deliver"}:
        return {"ok": False, "error": f"unknown local tool {name}"}
    if not device_online(user_id):
        return {
            "ok": False,
            "error": (
                "VS Code / local bridge offline. "
                "Open VS Code with AI Hub extension (aihub.pollJobs) connected to this Hub."
            ),
            "device_online": False,
        }
    timeout = 45.0 if name == "device_deliver" else 90.0
    job = enqueue(user_id=user_id, hub_id=hub_id, tool=name, args=arguments or {})
    return wait_result(job.id, timeout=timeout)
