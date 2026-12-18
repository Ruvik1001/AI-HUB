"""Process-tree helpers for trusted-local supervisor and tests."""

from __future__ import annotations

import os
import signal
import subprocess
import sys
from typing import Any


def kill_process_tree(pid: int, *, force: bool = True) -> None:
    """Terminate a process and its descendants best-effort."""
    if pid <= 0:
        return
    if sys.platform == "win32":
        flags = subprocess.CREATE_NO_WINDOW if hasattr(subprocess, "CREATE_NO_WINDOW") else 0
        subprocess.run(
            ["taskkill", "/PID", str(int(pid)), "/T", "/F"],
            check=False,
            capture_output=True,
            creationflags=flags,
        )
        return
    try:
        pgid = os.getpgid(pid)
    except ProcessLookupError:
        return
    sig = signal.SIGKILL if force else signal.SIGTERM
    try:
        os.killpg(pgid, sig)
    except ProcessLookupError:
        try:
            os.kill(pid, sig)
        except ProcessLookupError:
            pass


def start_new_session_kwargs() -> dict[str, Any]:
    """Kwargs for ``subprocess.Popen`` to isolate a process group."""
    if sys.platform == "win32":
        return {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP}
    return {"start_new_session": True}
