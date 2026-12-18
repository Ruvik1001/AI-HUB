"""Singleton lock, pid file, graceful shutdown — crash here must not take down IDE."""

from __future__ import annotations

import atexit
import os
import signal
import sys
import time
from pathlib import Path
from typing import Callable

from ai_hub_local_runtime.version import RUNTIME_VERSION


class SingletonError(RuntimeError):
    """Another Local Runtime instance already holds the lock."""


class ProcessLock:
    """Exclusive lock file + pid to prevent double start."""

    def __init__(self, lock_path: Path) -> None:
        self.lock_path = lock_path
        self._fh = None
        self._held = False

    def acquire(self) -> None:
        self.lock_path.parent.mkdir(parents=True, exist_ok=True)
        if self.lock_path.exists():
            try:
                text = self.lock_path.read_text(encoding="utf-8").strip()
                old_pid = int(text.splitlines()[0])
            except (OSError, ValueError):
                old_pid = -1
            if old_pid > 0 and _pid_alive(old_pid):
                raise SingletonError(
                    f"local runtime already running pid={old_pid} lock={self.lock_path}"
                )
            try:
                self.lock_path.unlink(missing_ok=True)
            except OSError:
                pass
        # Exclusive create
        flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY
        try:
            fd = os.open(str(self.lock_path), flags, 0o600)
        except FileExistsError as exc:
            raise SingletonError(f"lock race: {self.lock_path}") from exc
        self._fh = os.fdopen(fd, "w", encoding="utf-8")
        self._fh.write(f"{os.getpid()}\n{RUNTIME_VERSION}\n{time.time()}\n")
        self._fh.flush()
        self._held = True
        atexit.register(self.release)

    def release(self) -> None:
        if not self._held:
            return
        self._held = False
        try:
            if self._fh is not None:
                self._fh.close()
        except OSError:
            pass
        try:
            if self.lock_path.exists():
                text = self.lock_path.read_text(encoding="utf-8")
                if text.startswith(str(os.getpid())):
                    self.lock_path.unlink(missing_ok=True)
        except OSError:
            pass


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if sys.platform == "win32":
        import ctypes

        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        STILL_ACTIVE = 259
        handle = ctypes.windll.kernel32.OpenProcess(
            PROCESS_QUERY_LIMITED_INFORMATION, False, pid
        )
        if not handle:
            return False
        try:
            exit_code = ctypes.c_ulong()
            ok = ctypes.windll.kernel32.GetExitCodeProcess(handle, ctypes.byref(exit_code))
            return bool(ok) and exit_code.value == STILL_ACTIVE
        finally:
            ctypes.windll.kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


class ShutdownController:
    def __init__(self) -> None:
        self._stopping = False
        self._callbacks: list[Callable[[], None]] = []

    @property
    def stopping(self) -> bool:
        return self._stopping

    def on_shutdown(self, cb: Callable[[], None]) -> None:
        self._callbacks.append(cb)

    def install_signals(self) -> None:
        def _handler(signum: int, _frame: object) -> None:
            self.request_shutdown(reason=f"signal:{signum}")

        for sig in (signal.SIGINT, signal.SIGTERM):
            try:
                signal.signal(sig, _handler)
            except (ValueError, OSError):
                pass

    def request_shutdown(self, reason: str = "") -> None:
        if self._stopping:
            return
        self._stopping = True
        for cb in list(self._callbacks):
            try:
                cb()
            except Exception:  # noqa: BLE001 — shutdown must continue
                pass
