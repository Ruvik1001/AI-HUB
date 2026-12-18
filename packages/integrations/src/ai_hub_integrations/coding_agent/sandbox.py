"""Ephemeral isolated workspace — checkout pinned SHA, run tests without GH tokens."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

# Never leak these into untrusted test/agent child processes
_STRIP_ENV_PREFIXES = (
    "GITHUB_",
    "GH_",
    "AIHUB_INTEGRATION",
    "INTEGRATION_SECRET",
    "AWS_",
    "AZURE_",
    "OPENAI_",
    "ANTHROPIC_",
)
_STRIP_ENV_KEYS = frozenset(
    {
        "ACCESS_TOKEN",
        "REFRESH_TOKEN",
        "DATABASE_URL",
        "REDIS_URL",
        "JWT_SECRET",
        "DOCKER_HOST",
    }
)

FIXTURE_MARKER = "AIHUB_CODING_FIXTURE_V1"


@dataclass
class SandboxResult:
    ok: bool
    workspace: str
    base_sha: str
    tests_run: bool = False
    tests_passed: bool = False
    test_report: dict[str, Any] = field(default_factory=dict)
    changed_files: list[str] = field(default_factory=list)
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    logs: str = ""
    error: str | None = None


def fixture_root() -> Path:
    return Path(__file__).resolve().parent.parent / "fixtures" / "coding_demo"


def _scrubbed_env() -> dict[str, str]:
    out: dict[str, str] = {}
    for k, v in os.environ.items():
        ku = k.upper()
        if ku in _STRIP_ENV_KEYS:
            continue
        if any(ku.startswith(p) for p in _STRIP_ENV_PREFIXES):
            continue
        if "TOKEN" in ku or "SECRET" in ku or "PASSWORD" in ku:
            continue
        out[k] = v
    # Explicit markers for child
    out["AIHUB_SANDBOX"] = "1"
    out["AIHUB_SANDBOX_NETWORK"] = os.getenv("AIHUB_SANDBOX_NETWORK", "0")
    out.pop("GITHUB_TOKEN", None)
    out.pop("GH_TOKEN", None)
    return out


def assert_no_github_token_in_env(env: dict[str, str]) -> None:
    for k, v in env.items():
        ku = k.upper()
        if "GITHUB" in ku and "TOKEN" in ku:
            raise RuntimeError("token_leak_to_sandbox")
        if isinstance(v, str) and (v.startswith("ghp_") or v.startswith("gho_") or v.startswith("github_pat_")):
            raise RuntimeError("token_leak_to_sandbox_value")


def create_workspace_from_fixture(*, base_sha_hint: str | None = None) -> tuple[Path, str]:
    """Copy fixture repo into a temp workspace; compute content SHA as pin."""
    src = fixture_root()
    if not src.is_dir():
        raise FileNotFoundError(f"fixture_missing:{src}")
    root = Path(tempfile.mkdtemp(prefix="aihub-sandbox-"))
    dest = root / "repo"
    shutil.copytree(src, dest)
    # Immutable pin: hash of tracked content (deterministic for fixture)
    import hashlib

    h = hashlib.sha1(usedforsecurity=False)
    for path in sorted(dest.rglob("*")):
        if path.is_file() and ".git" not in path.parts:
            h.update(path.relative_to(dest).as_posix().encode())
            h.update(path.read_bytes())
    sha = base_sha_hint if base_sha_hint and len(base_sha_hint) == 40 else h.hexdigest()
    (dest / ".aihub_base_sha").write_text(sha + "\n", encoding="utf-8")
    return dest, sha


def create_workspace_at_sha(
    *,
    clone_url: str,
    base_sha: str,
    work_root: Path | None = None,
) -> tuple[Path, str]:
    """Clone/fetch and checkout immutable SHA. No Docker socket; no host mounts beyond temp."""
    if not base_sha or len(base_sha) < 7:
        raise ValueError("invalid_base_sha")
    root = work_root or Path(tempfile.mkdtemp(prefix="aihub-sandbox-"))
    dest = root / "repo"
    env = _scrubbed_env()
    assert_no_github_token_in_env(env)
    # Shallow clone then fetch SHA (may fail for very old SHAs — caller handles)
    r = subprocess.run(
        ["git", "clone", "--depth", "50", clone_url, str(dest)],
        capture_output=True,
        text=True,
        env=env,
        timeout=120,
        check=False,
    )
    if r.returncode != 0:
        raise RuntimeError(f"git_clone_failed:{r.stderr[:500]}")
    r2 = subprocess.run(
        ["git", "checkout", "--force", base_sha],
        cwd=str(dest),
        capture_output=True,
        text=True,
        env=env,
        timeout=60,
        check=False,
    )
    if r2.returncode != 0:
        # try fetch the commit
        subprocess.run(
            ["git", "fetch", "--depth", "1", "origin", base_sha],
            cwd=str(dest),
            capture_output=True,
            text=True,
            env=env,
            timeout=60,
            check=False,
        )
        r3 = subprocess.run(
            ["git", "checkout", "--force", base_sha],
            cwd=str(dest),
            capture_output=True,
            text=True,
            env=env,
            timeout=60,
            check=False,
        )
        if r3.returncode != 0:
            raise RuntimeError(f"git_checkout_failed:{r3.stderr[:500]}")
    return dest, base_sha


def path_allowed(workspace: Path, rel: str) -> bool:
    norm = rel.replace("\\", "/").lstrip("/")
    if norm.startswith("..") or "/../" in f"/{norm}/":
        return False
    if norm.startswith(".git/") or norm == ".git":
        return False
    target = (workspace / norm).resolve()
    try:
        target.relative_to(workspace.resolve())
    except ValueError:
        return False
    return True


def write_file(workspace: Path, rel: str, content: str, *, tool_calls: list[dict[str, Any]]) -> None:
    if not path_allowed(workspace, rel):
        raise PermissionError(f"path_not_allowed:{rel}")
    # Resource cap
    if len(content.encode("utf-8")) > 512_000:
        raise ValueError("file_too_large")
    path = workspace / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    tool_calls.append({"tool": "write_file", "path": rel, "bytes": len(content.encode("utf-8"))})


def apply_fixture_fix(workspace: Path, tool_calls: list[dict[str, Any]]) -> list[str]:
    """Deterministic coding-agent step for the fixture repo (broken → fixed greet)."""
    app = workspace / "src" / "app.py"
    if not app.is_file():
        raise FileNotFoundError("fixture_app_missing")
    fixed = (
        '"""Demo app for AI-HUB coding-agent sandbox."""\n\n'
        "def greet(name: str) -> str:\n"
        '    return f"hello, {name}"\n'
    )
    write_file(workspace, "src/app.py", fixed, tool_calls=tool_calls)
    log = (
        "# AI-HUB change log\n\n"
        "- Fixed `greet` to return expected greeting (sandbox coding agent).\n"
        f"- Fixture marker: {FIXTURE_MARKER}\n"
    )
    write_file(workspace, ".aihub/CHANGE_LOG.md", log, tool_calls=tool_calls)
    return ["src/app.py", ".aihub/CHANGE_LOG.md"]


def run_tests_isolated(workspace: Path, *, timeout_sec: float = 60.0) -> dict[str, Any]:
    """Run repository tests with scrubbed env (no GH token, network disabled by policy flag)."""
    env = _scrubbed_env()
    assert_no_github_token_in_env(env)
    # Prefer pytest if present
    test_dir = workspace / "tests"
    if not test_dir.is_dir():
        return {
            "ok": False,
            "error": "no_tests_directory",
            "tests_run": False,
            "passed": False,
            "stdout": "",
            "stderr": "",
            "env_has_github_token": False,
        }
    py = os.getenv("AIHUB_SANDBOX_PYTHON") or sys.executable
    cmd = [py, "-m", "pytest", "tests", "-q", "--tb=short"]
    # Local imports (src/) without installing the fixture package
    env["PYTHONPATH"] = str(workspace) + os.pathsep + env.get("PYTHONPATH", "")
    # Prove token isolation
    env_has = any("TOKEN" in k.upper() and "GITHUB" in k.upper() for k in env)
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(workspace),
            capture_output=True,
            text=True,
            env=env,
            timeout=timeout_sec,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return {
            "ok": False,
            "error": "test_timeout",
            "tests_run": True,
            "passed": False,
            "stdout": "",
            "stderr": "timeout",
            "env_has_github_token": env_has,
        }
    passed = proc.returncode == 0
    return {
        "ok": passed,
        "error": None if passed else "tests_failed",
        "tests_run": True,
        "passed": passed,
        "exit_code": proc.returncode,
        "stdout": (proc.stdout or "")[:8000],
        "stderr": (proc.stderr or "")[:4000],
        "env_has_github_token": env_has,
        "command": cmd,
    }


def collect_diff_files(workspace: Path, changed: list[str]) -> dict[str, str]:
    out: dict[str, str] = {}
    for rel in changed:
        p = workspace / rel
        if p.is_file() and path_allowed(workspace, rel):
            out[rel] = p.read_text(encoding="utf-8")
    return out


def cleanup_workspace(workspace: Path) -> None:
    root = workspace.parent if workspace.name == "repo" else workspace
    shutil.rmtree(root, ignore_errors=True)
