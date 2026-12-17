"""Project intelligence — clone allowlisted remotes and update structure index."""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import uuid
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from ai_hub_core.models import Project

from ai_hub_projects.service import ProjectService

_DEFAULT_HOSTS = frozenset(
    {
        "github.com",
        "gitlab.com",
        "bitbucket.org",
        "127.0.0.1",
        "localhost",
    }
)


def _allowed_hosts() -> set[str]:
    raw = os.getenv("AIHUB_INDEX_ALLOW_HOSTS", "")
    extra = {h.strip().lower() for h in raw.split(",") if h.strip()}
    return set(_DEFAULT_HOSTS) | extra


def _git_host_allowed(git_url: str) -> tuple[bool, str]:
    try:
        parsed = urlparse(git_url)
    except Exception:  # noqa: BLE001
        return False, "invalid_url"
    host = (parsed.hostname or "").lower()
    if not host:
        return False, "missing_host"
    if host not in _allowed_hosts():
        return False, f"host_not_allowlisted:{host}"
    if parsed.scheme not in {"http", "https", "git"}:
        return False, f"scheme_not_allowed:{parsed.scheme}"
    return True, host


def _detect_languages(root: Path) -> list[str]:
    ext_map = {
        ".py": "python",
        ".ts": "typescript",
        ".tsx": "typescript",
        ".js": "javascript",
        ".jsx": "javascript",
        ".go": "go",
        ".rs": "rust",
        ".java": "java",
        ".kt": "kotlin",
        ".cs": "csharp",
        ".rb": "ruby",
        ".php": "php",
        ".md": "markdown",
    }
    found: set[str] = set()
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        if any(p.startswith(".") for p in path.parts):
            continue
        lang = ext_map.get(path.suffix.lower())
        if lang:
            found.add(lang)
        if len(found) >= 12:
            break
    return sorted(found)


def _entrypoints(root: Path) -> list[str]:
    candidates = [
        "pyproject.toml",
        "package.json",
        "Cargo.toml",
        "go.mod",
        "Dockerfile",
        "docker-compose.yml",
        "README.md",
        "apps/api",
        "apps/web",
    ]
    return [c for c in candidates if (root / c).exists()]


def _tree_summary(root: Path, *, limit: int = 80) -> list[str]:
    rows: list[str] = []
    for path in sorted(root.rglob("*")):
        if any(p.startswith(".") for p in path.parts):
            continue
        rel = str(path.relative_to(root)).replace("\\", "/")
        if path.is_dir():
            rows.append(rel + "/")
        else:
            rows.append(rel)
        if len(rows) >= limit:
            break
    return rows


def clone_and_analyze(git_url: str, *, depth: int = 1) -> dict[str, Any]:
    ok_host, host_or_err = _git_host_allowed(git_url)
    if not ok_host:
        return {"ok": False, "error": host_or_err, "status": "denied"}
    if shutil.which("git") is None:
        return {"ok": False, "error": "git_not_installed", "status": "unavailable"}
    tmp = tempfile.mkdtemp(prefix="aihub-index-")
    try:
        proc = subprocess.run(
            ["git", "clone", "--depth", str(depth), git_url, tmp],
            capture_output=True,
            text=True,
            timeout=int(os.getenv("AIHUB_INDEX_CLONE_TIMEOUT", "120")),
            check=False,
        )
        if proc.returncode != 0:
            return {
                "ok": False,
                "status": "clone_failed",
                "error": (proc.stderr or proc.stdout or "clone_failed")[-2000:],
                "host": host_or_err,
            }
        root = Path(tmp)
        langs = _detect_languages(root)
        entries = _entrypoints(root)
        tree = _tree_summary(root)
        return {
            "ok": True,
            "status": "indexed",
            "host": host_or_err,
            "languages": langs,
            "entrypoints": entries,
            "tree": tree,
            "file_count": sum(1 for p in root.rglob("*") if p.is_file()),
        }
    except subprocess.TimeoutExpired:
        return {"ok": False, "status": "timeout", "error": "clone_timeout"}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "status": "error", "error": str(exc)}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


async def request_index(svc: ProjectService, project_id: uuid.UUID) -> dict[str, Any]:
    p = await svc.get(project_id)
    if not p:
        return {"ok": False, "error": "not_found"}
    if p.mode != "remote":
        return {
            "ok": False,
            "status": "unsupported",
            "error": "local_projects_use_device_bridge",
            "project_id": str(p.id),
        }
    if not p.git_url:
        return {"ok": False, "error": "missing_git_url", "project_id": str(p.id)}

    meta = dict(p.meta or {})
    meta["index_status"] = "running"
    meta["indexed"] = False
    p.meta = meta
    await svc.session.flush()

    analysis = clone_and_analyze(p.git_url)
    meta = dict(p.meta or {})
    if analysis.get("ok"):
        meta["index_status"] = "indexed"
        meta["indexed"] = True
        meta["languages"] = analysis.get("languages") or []
        meta["entrypoints"] = analysis.get("entrypoints") or []
        meta["tree_preview"] = analysis.get("tree") or []
        meta["file_count"] = analysis.get("file_count")
        meta.pop("index_note", None)
    else:
        meta["index_status"] = analysis.get("status") or "failed"
        meta["indexed"] = False
        meta["index_error"] = analysis.get("error")
    p.meta = meta
    await svc.session.flush()
    return {
        "ok": bool(analysis.get("ok")),
        "status": meta["index_status"],
        "project_id": str(p.id),
        "runtime": "clone_analyze",
        "languages": meta.get("languages"),
        "error": meta.get("index_error"),
    }


def architecture_stub(project: Project) -> dict[str, Any]:
    meta = dict(project.meta or {})
    if meta.get("indexed"):
        return {
            "project_id": str(project.id),
            "mode": project.mode,
            "languages": meta.get("languages") or [],
            "entrypoints": meta.get("entrypoints") or [],
            "status": "indexed",
        }
    return {
        "project_id": str(project.id),
        "mode": project.mode,
        "languages": [],
        "entrypoints": [],
        "status": "unimplemented",
        "note": "Call POST /projects/{id}/index for remote repos on allowlisted hosts",
    }
