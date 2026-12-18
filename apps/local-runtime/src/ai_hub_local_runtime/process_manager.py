"""Process manager — allowlisted binaries only; never exec model-metadata shell."""

from __future__ import annotations

import logging
import os
import shutil
import signal
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

log = logging.getLogger("ai_hub_local_runtime.process")

# Basename allowlist (resolved via PATH or absolute path whose basename matches).
ALLOWED_EXECUTABLES: frozenset[str] = frozenset(
    {
        "ollama",
        "ollama.exe",
        "llama-server",
        "llama-server.exe",
        "python",
        "python.exe",
        "python3",
        "python3.exe",
    }
)

# Per-binary allowed argument prefixes / exact tokens (fail-closed).
_ARG_RULES: dict[str, frozenset[str]] = {
    "ollama": frozenset({"serve"}),
    "llama-server": frozenset(
        {
            "-m",
            "--model",
            "--port",
            "--host",
            "-c",
            "--ctx-size",
            "-ngl",
            "--n-gpu-layers",
            "--jinja",
            "-v",
            "--verbose",
        }
    ),
    "python": frozenset({"-m", "ai_hub_local_runtime.fixture_engine", "--host", "--port", "--token"}),
}


class ProcessPolicyError(ValueError):
    """Rejected executable or arguments."""


@dataclass
class ManagedProcess:
    name: str
    argv: list[str]
    pid: int | None = None
    proc: subprocess.Popen[Any] | None = None
    started_at: float = 0.0
    meta: dict[str, Any] = field(default_factory=dict)

    def is_alive(self) -> bool:
        if self.proc is None:
            return False
        return self.proc.poll() is None

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "pid": self.pid,
            "alive": self.is_alive(),
            "argv0": self.argv[0] if self.argv else "",
            "started_at": self.started_at,
            "returncode": None if self.proc is None else self.proc.poll(),
            "meta": dict(self.meta),
        }


def _normalize_exe_key(basename: str) -> str:
    """Map python3.12 / python3.12.exe → python for allowlist + arg rules."""
    key = basename.lower().removesuffix(".exe")
    if key == "python" or key.startswith("python3"):
        return "python"
    return key


def _exe_allowlisted(basename: str) -> bool:
    base = basename.lower()
    if base in ALLOWED_EXECUTABLES:
        return True
    # Versioned CPython on Linux CI: python3.12, python3.11, …
    stem = base.removesuffix(".exe")
    if stem.startswith("python3") and stem[7:].replace(".", "").isdigit():
        return True
    if stem.startswith("python") and stem[6:].replace(".", "").isdigit():
        return True
    return False


def resolve_executable(candidate: str) -> Path:
    """Resolve and validate basename against allowlist.

    Do not follow symlinks for the returned path: venv `python` often links to a
    versioned toolcache binary, and executing the realpath drops venv site-packages
    (fixture_engine then exits with ModuleNotFoundError).
    """
    raw = (candidate or "").strip()
    if not raw:
        raise ProcessPolicyError("empty_executable")
    if os.sep in raw or (os.altsep and os.altsep in raw):
        path = Path(os.path.abspath(raw))
        base = path.name.lower()
        real_base = Path(os.path.realpath(path)).name.lower() if path.exists() else base
        if not (_exe_allowlisted(base) or _exe_allowlisted(real_base)):
            raise ProcessPolicyError(f"executable_not_allowlisted:{base}")
        if not path.exists():
            raise ProcessPolicyError(f"executable_not_found:{path}")
        return path
    found = shutil.which(raw)
    if not found:
        raise ProcessPolicyError(f"executable_not_on_path:{raw}")
    path = Path(os.path.abspath(found))
    base = path.name.lower()
    real_base = Path(os.path.realpath(path)).name.lower() if path.exists() else base
    if not (_exe_allowlisted(base) or _exe_allowlisted(real_base)):
        raise ProcessPolicyError(f"executable_not_allowlisted:{path.name}")
    return path


def validate_argv(exe_basename: str, args: list[str]) -> None:
    """Validate argv[1:] against allowlisted tokens — no shell, no `;|&`."""
    key = _normalize_exe_key(exe_basename)
    allowed = _ARG_RULES.get(key)
    if allowed is None:
        raise ProcessPolicyError(f"no_arg_rules:{key}")
    for a in args:
        if any(c in a for c in (";", "|", "&", "`", "$(", "\n", "\r")):
            raise ProcessPolicyError("forbidden_shell_metachar")
        # Values after flags are paths/ports — only validate flag tokens themselves
        if a.startswith("-") or a in allowed or _is_safe_value(a):
            if a.startswith("-") and a not in allowed and not _flag_prefix_ok(a, allowed):
                raise ProcessPolicyError(f"arg_not_allowlisted:{a}")
            continue
        if a not in allowed:
            # Non-flag value (model path, module name, host, port)
            if not _is_safe_value(a):
                raise ProcessPolicyError(f"unsafe_arg_value:{a[:40]}")


def _flag_prefix_ok(flag: str, allowed: frozenset[str]) -> bool:
    return flag in allowed


def _is_safe_value(value: str) -> bool:
    if not value:
        return False
    # Absolute/relative paths, numbers, module names, IPv4
    if any(c in value for c in (";", "|", "&", "`", "\n", "\r")):
        return False
    return True


def find_listening_pids(port: int) -> list[int]:
    """Best-effort: find PIDs listening on TCP port (Windows netstat / Unix ss)."""
    pids: list[int] = []
    try:
        if sys.platform == "win32":
            out = subprocess.check_output(
                ["netstat", "-ano", "-p", "tcp"],
                text=True,
                timeout=10,
                stderr=subprocess.DEVNULL,
            )
            needle = f":{port} "
            for line in out.splitlines():
                if "LISTENING" not in line.upper() or needle not in line:
                    continue
                parts = line.split()
                try:
                    pids.append(int(parts[-1]))
                except ValueError:
                    continue
        else:
            out = subprocess.check_output(
                ["ss", "-ltnp"],
                text=True,
                timeout=10,
                stderr=subprocess.DEVNULL,
            )
            for line in out.splitlines():
                if f":{port}" not in line:
                    continue
                # pid=1234
                import re

                m = re.search(r"pid=(\d+)", line)
                if m:
                    pids.append(int(m.group(1)))
    except (OSError, subprocess.SubprocessError):
        pass
    return list(dict.fromkeys(pids))


class ProcessManager:
    def __init__(self, *, max_children: int = 4) -> None:
        self._children: dict[str, ManagedProcess] = {}
        self.max_children = max(1, int(max_children))

    def get(self, name: str) -> ManagedProcess | None:
        return self._children.get(name)

    def alive_count(self) -> int:
        return sum(1 for m in self._children.values() if m.is_alive())

    def list_diagnostics(self) -> list[dict[str, Any]]:
        return [m.to_dict() for m in self._children.values()]

    def spawn(
        self,
        name: str,
        executable: str,
        args: list[str],
        *,
        env: dict[str, str] | None = None,
        cwd: Path | None = None,
        start_timeout_sec: float = 30.0,
        ready_check: Any | None = None,
    ) -> ManagedProcess:
        if name in self._children and self._children[name].is_alive():
            raise ProcessPolicyError(f"already_running:{name}")
        # Reap dead slots before enforcing cap
        for dead in self.reap_zombies():
            self._children.pop(dead, None)
        if self.alive_count() >= self.max_children and name not in self._children:
            raise ProcessPolicyError(f"max_children_exceeded:{self.max_children}")
        path = resolve_executable(executable)
        validate_argv(path.name, args)
        argv = [str(path), *args]
        log.info("spawn name=%s argv0=%s", name, argv[0])
        popen_env = os.environ.copy()
        if env:
            popen_env.update(env)
        # Never use shell=True
        # DEVNULL avoids PIPE buffer deadlocks on long-lived engines
        proc = subprocess.Popen(
            argv,
            env=popen_env,
            cwd=str(cwd) if cwd else None,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            text=True,
            shell=False,
        )
        mp = ManagedProcess(name=name, argv=argv, pid=proc.pid, proc=proc, started_at=time.time())
        self._children[name] = mp
        deadline = time.time() + max(1.0, start_timeout_sec)
        if ready_check is not None:
            while time.time() < deadline:
                if proc.poll() is not None:
                    raise RuntimeError(f"process_exited_early:{name} rc={proc.returncode}")
                try:
                    if ready_check():
                        return mp
                except Exception:  # noqa: BLE001
                    pass
                time.sleep(0.2)
            self.terminate(name, reason="start_timeout")
            raise TimeoutError(f"start_timeout:{name}")
        return mp

    def terminate(self, name: str, *, reason: str = "", grace_sec: float = 5.0) -> bool:
        mp = self._children.get(name)
        if mp is None or mp.proc is None:
            return False
        proc = mp.proc
        if proc.poll() is not None:
            return True
        log.info("terminate name=%s reason=%s", name, reason)
        try:
            if sys.platform == "win32":
                proc.terminate()
            else:
                proc.send_signal(signal.SIGTERM)
        except OSError:
            pass
        deadline = time.time() + grace_sec
        while time.time() < deadline:
            if proc.poll() is not None:
                return True
            time.sleep(0.1)
        try:
            proc.kill()
        except OSError:
            pass
        return proc.poll() is not None

    def terminate_all(self, *, reason: str = "shutdown") -> None:
        for name in list(self._children):
            self.terminate(name, reason=reason)

    def reap_zombies(self) -> list[str]:
        dead: list[str] = []
        for name, mp in list(self._children.items()):
            if mp.proc and mp.proc.poll() is not None:
                dead.append(name)
        return dead

    def kill_hung(self, name: str, *, max_age_sec: float) -> bool:
        mp = self._children.get(name)
        if mp is None or not mp.is_alive():
            return False
        if time.time() - mp.started_at < max_age_sec:
            return False
        return self.terminate(name, reason="hung_timeout")
