"""Job queue for VS Code / local PC bridge agents (Redis-backed when available)."""

from __future__ import annotations

import json
import threading
import time
import uuid
from dataclasses import asdict, dataclass, field

from ai_hub_core.redis_store import get_redis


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

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> LocalJob:
        return cls(
            id=str(data["id"]),
            user_id=str(data["user_id"]),
            hub_id=str(data["hub_id"]),
            tool=str(data.get("tool") or ""),
            args=dict(data.get("args") or {}),
            created_at=float(data.get("created_at") or time.time()),
            status=str(data.get("status") or "pending"),
            result=data.get("result"),
        )


_LOCK = threading.Lock()
_JOBS: dict[str, LocalJob] = {}
_BY_USER: dict[str, list[str]] = {}
# last poll heartbeat from devices
_DEVICES: dict[str, float] = {}
_DEVICE_META: dict[str, dict] = {}
_JOB_TTL = 6 * 3600


def _job_key(job_id: str) -> str:
    return f"aihub:localjob:{job_id}"


def _user_key(user_id: str) -> str:
    return f"aihub:localjobs:user:{user_id}"


def _persist(job: LocalJob) -> None:
    r = get_redis()
    if not r:
        return
    r.setex(_job_key(job.id), _JOB_TTL, json.dumps(job.to_dict(), default=str))
    r.sadd(_user_key(job.user_id), job.id)
    r.expire(_user_key(job.user_id), _JOB_TTL)


def _load_job(job_id: str) -> LocalJob | None:
    with _LOCK:
        if job_id in _JOBS:
            return _JOBS[job_id]
    r = get_redis()
    if not r:
        return None
    raw = r.get(_job_key(job_id))
    if not raw:
        return None
    try:
        job = LocalJob.from_dict(json.loads(raw))
    except (json.JSONDecodeError, KeyError, TypeError):
        return None
    with _LOCK:
        _JOBS[job.id] = job
        ids = _BY_USER.setdefault(job.user_id, [])
        if job.id not in ids:
            ids.append(job.id)
    return job

LOCAL_TOOL_NAMES = frozenset(
    {
        "local_read",
        "local_write",
        "local_list",
        "local_run",
        "local_exec",
        "local_ops_catalog",
        "local_grep",
        "local_glob",
        "local_tree",
        "local_apply_patch",
        "local_staging_apply",
        "local_staging_discard",
        "local_staging_list",
        "device_deliver",
    }
)

LOCAL_READONLY_NAMES = frozenset(
    {
        "local_read",
        "local_list",
        "local_grep",
        "local_glob",
        "local_tree",
    }
)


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
                "bridge_protocol",
                "exec_model",
                "freeform_shell",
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
    _persist(job)
    return job


def claim_next(user_id: str) -> LocalJob | None:
    heartbeat(user_id)
    # Hydrate from Redis set if memory empty (API restart recovery).
    r = get_redis()
    if r:
        for jid in r.smembers(_user_key(user_id)) or []:
            _load_job(str(jid))
    with _LOCK:
        for jid in list(_BY_USER.get(user_id, [])):
            job = _JOBS.get(jid) or _load_job(jid)
            if job and job.status == "pending":
                job.status = "running"
                _persist(job)
                return job
    return None


def complete(job_id: str, result: dict, *, ok: bool = True) -> LocalJob | None:
    job = _load_job(job_id)
    with _LOCK:
        job = _JOBS.get(job_id) or job
        if not job:
            return None
        job.status = "done" if ok else "error"
        job.result = result
        _JOBS[job_id] = job
    _persist(job)
    return job


def wait_result(job_id: str, timeout: float = 60.0, abort_check=None) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        job = _load_job(job_id)
        with _LOCK:
            job = _JOBS.get(job_id) or job
            if not job:
                return {"ok": False, "error": "job not found"}
            if job.status in {"done", "error"}:
                return job.result or {"ok": False, "error": "empty result"}
        if abort_check and abort_check():
            with _LOCK:
                job2 = _JOBS.get(job_id) or _load_job(job_id)
                if job2 and job2.status in {"pending", "running"}:
                    job2.status = "error"
                    job2.result = {"ok": False, "error": "aborted"}
                    _persist(job2)
            return {"ok": False, "error": "aborted", "aborted": True}
        time.sleep(0.35)
    job = _load_job(job_id)
    with _LOCK:
        job = _JOBS.get(job_id) or job
        final_status = job.status if job else None
        hb3 = _DEVICES.get(job.user_id) if job else None
        if job and job.status in {"running", "pending"}:
            job.status = "timeout"
            _persist(job)
    return {
        "ok": False,
        "error": f"local bridge timeout after {timeout:.0f}s — is VS Code extension polling?",
        "debug": {
            "job_id": job_id,
            "final_status": final_status,
            "hb_age": (round(time.time() - hb3, 2) if hb3 else None),
        },
    }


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
            "description": (
                "Write/create a full file on the user's PC via VS Code bridge (workspace only). "
                "For surgical edits prefer local_apply_patch. Writes are reviewable (diff/rollback) in VS Code."
            ),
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
            "name": "local_apply_patch",
            "description": (
                "Surgical single-file edit on the PC: prefer old_string+new_string search-replace; "
                "or unified diff in patch. Prefer this over local_write for large files."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "old_string": {"type": "string", "description": "Exact text to find"},
                    "new_string": {"type": "string", "description": "Replacement text"},
                    "replace_all": {"type": "boolean"},
                    "patch": {"type": "string", "description": "Unified diff body (optional)"},
                },
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "local_list",
            "description": (
                "List one directory on the user's PC (non-recursive, capped). "
                "For finding files by name use local_glob; for content search use local_grep; "
                "for a compact overview use local_tree — do NOT walk the repo via repeated local_list."
            ),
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
            "name": "local_grep",
            "description": (
                "Search file contents in the workspace (ripgrep if available). "
                "PRIMARY tool to find where a symbol/string is used. Returns path:line:snippet. "
                "Do not invent matches — call this instead of guessing paths."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "pattern": {"type": "string", "description": "Regex or literal pattern"},
                    "glob": {"type": "string", "description": "Optional file glob, e.g. **/*.ts"},
                    "path": {"type": "string", "description": "Subdirectory or file to search"},
                    "max_hits": {"type": "integer", "description": "Default 40"},
                },
                "required": ["pattern"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "local_glob",
            "description": (
                "Find files by glob pattern (e.g. **/*Service*.ts, **/package.json). "
                "Use this to locate files by name — not local_list walks."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "pattern": {"type": "string"},
                    "path": {"type": "string", "description": "Optional subdirectory"},
                    "max_hits": {"type": "integer"},
                },
                "required": ["pattern"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "local_tree",
            "description": (
                "Compact directory tree (depth 2–3 by default), skipping node_modules/.git/dist. "
                "Use for orientation; then local_grep/local_glob for real search."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "depth": {"type": "integer", "description": "1–4, default 2"},
                    "max_entries": {"type": "integer"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "local_exec",
            "description": (
                "Run a typed local operation on the user's PC via VS Code bridge (argv catalog). "
                "Preferred over local_run. Ops: git.status, git.diff, git.log, git.add, git.commit, "
                "test.pytest, test.npm, build.npm, pkg.uv_sync, pkg.npm_ci. "
                "High-risk ops require user approval in VS Code. No free-form shell."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "op": {
                        "type": "string",
                        "description": "Catalog op id, e.g. git.status or test.pytest",
                    },
                    "path": {"type": "string"},
                    "message": {"type": "string", "description": "For git.commit"},
                    "target": {"type": "string", "description": "For test.pytest"},
                    "script": {"type": "string", "description": "For build.npm allowlisted script"},
                    "k": {"type": "string", "description": "pytest -k expression"},
                    "timeout_sec": {"type": "integer"},
                },
                "required": ["op"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "local_ops_catalog",
            "description": "List typed local_exec operations available on the PC bridge.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "local_run",
            "description": (
                "DEPRECATED free-form shell. Production profile rejects command strings. "
                "Prefer local_exec {op}. If op is set, runs that typed op. "
                "Interactive shell only when user enabled trusted shell (dev) and confirms."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "op": {"type": "string", "description": "Prefer typed op id"},
                    "command": {
                        "type": "string",
                        "description": "Free-form shell — disabled in production",
                    },
                    "timeout_sec": {"type": "integer"},
                },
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
    abort_check=None,
) -> dict:
    if name not in LOCAL_TOOL_NAMES:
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
    return wait_result(job.id, timeout=timeout, abort_check=abort_check)
