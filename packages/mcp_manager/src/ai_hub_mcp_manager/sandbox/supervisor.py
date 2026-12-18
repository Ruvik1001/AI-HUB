"""STDIO supervisor for trusted_local_dev — process group + wall-clock timeout.

Usage (invoked as the MCP STDIO command)::

    python -m ai_hub_mcp_manager.sandbox.supervisor --timeout 60 -- -- cmd args…
"""

from __future__ import annotations

import argparse
import os
import signal
import subprocess
import sys
import threading
import time

from ai_hub_mcp_manager.sandbox.process_group import kill_process_tree, start_new_session_kwargs


def _bounded_pump(src, dst, limit: int, overflow_flag: list[bool]) -> None:
    remaining = limit
    try:
        while True:
            chunk = src.read(8192)
            if not chunk:
                break
            if remaining <= 0:
                overflow_flag[0] = True
                continue
            take = chunk[:remaining]
            out = dst.buffer if hasattr(dst, "buffer") else dst
            out.write(take)
            out.flush()
            remaining -= len(take)
            if len(chunk) > len(take):
                overflow_flag[0] = True
    except Exception:  # noqa: BLE001
        pass


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="aihub-mcp-supervisor")
    parser.add_argument("--timeout", type=float, default=60.0)
    parser.add_argument("--stdout-limit", type=int, default=1_048_576)
    parser.add_argument("--stderr-limit", type=int, default=262_144)
    parser.add_argument("command", nargs=argparse.REMAINDER)
    ns = parser.parse_args(argv)

    cmd = list(ns.command)
    if cmd and cmd[0] == "--":
        cmd = cmd[1:]
    if not cmd:
        print("supervisor: missing command", file=sys.stderr)
        return 2

    popen_kwargs = start_new_session_kwargs()
    capture = (os.getenv("AIHUB_SUPERVISOR_CAPTURE") or "").strip() == "1"

    if capture:
        proc = subprocess.Popen(
            cmd,
            stdin=sys.stdin,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            **popen_kwargs,
        )
        overflow_out: list[bool] = [False]
        overflow_err: list[bool] = [False]
        threading.Thread(
            target=_bounded_pump,
            args=(proc.stdout, sys.stdout, ns.stdout_limit, overflow_out),
            daemon=True,
        ).start()
        threading.Thread(
            target=_bounded_pump,
            args=(proc.stderr, sys.stderr, ns.stderr_limit, overflow_err),
            daemon=True,
        ).start()
    else:
        proc = subprocess.Popen(
            cmd,
            stdin=sys.stdin,
            stdout=sys.stdout,
            stderr=sys.stderr,
            **popen_kwargs,
        )

    def _shutdown(*_frame) -> None:
        kill_process_tree(proc.pid, force=True)

    signal.signal(signal.SIGTERM, _shutdown)
    if hasattr(signal, "SIGINT"):
        signal.signal(signal.SIGINT, _shutdown)

    deadline = time.monotonic() + float(ns.timeout)
    try:
        while True:
            rc = proc.poll()
            if rc is not None:
                return int(rc)
            if time.monotonic() >= deadline:
                kill_process_tree(proc.pid, force=True)
                print("supervisor: wall-clock timeout", file=sys.stderr)
                return 124
            time.sleep(0.05)
    except KeyboardInterrupt:
        kill_process_tree(proc.pid, force=True)
        return 130
    finally:
        if proc.poll() is None:
            kill_process_tree(proc.pid, force=True)


if __name__ == "__main__":
    raise SystemExit(main())
