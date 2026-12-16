"""Allowlisted SSH execution for Operator Mode (credentials from Hub secrets, never from chat)."""

from __future__ import annotations

import os
import re
import tempfile
from pathlib import Path

import paramiko

DEFAULT_ALLOWLIST = [
    "127.0.0.1",
    "localhost",
    "203.0.113.10",
    "203.0.113.11",
]


def ssh_allowlist() -> set[str]:
    raw = os.getenv("SSH_ALLOWLIST", ",".join(DEFAULT_ALLOWLIST))
    return {x.strip() for x in raw.split(",") if x.strip()}


def is_host_allowed(host: str) -> bool:
    h = host.strip().lower()
    return h in {x.lower() for x in ssh_allowlist()}


def _load_pkey() -> paramiko.PKey | None:
    key_path = os.getenv("SSH_PRIVATE_KEY_PATH", "")
    key_inline = os.getenv("SSH_PRIVATE_KEY", "")
    path: Path | None = None
    tmp: str | None = None
    if key_path and Path(key_path).exists():
        path = Path(key_path)
    elif key_inline.strip():
        fd, tmp = tempfile.mkstemp(prefix="aihub_ssh_", text=True)
        os.close(fd)
        Path(tmp).write_text(key_inline.replace("\\n", "\n"))
        os.chmod(tmp, 0o600)
        path = Path(tmp)
    if not path:
        return None
    try:
        for loader in (paramiko.Ed25519Key, paramiko.RSAKey, paramiko.ECDSAKey):
            try:
                return loader.from_private_key_file(str(path))
            except Exception:  # noqa: BLE001
                continue
    finally:
        if tmp:
            try:
                os.unlink(tmp)
            except OSError:
                pass
    return None


def ssh_run(*, host: str, command: str, user: str | None = None, timeout: int = 45) -> dict:
    """Run a remote command. Returns {ok, host, command, stdout, stderr, error?}."""
    host = host.strip()
    command = command.strip()
    if not is_host_allowed(host):
        return {
            "ok": False,
            "host": host,
            "command": command,
            "stdout": "",
            "stderr": "",
            "error": f"Host not in SSH_ALLOWLIST: {host}",
        }
    if not command:
        return {
            "ok": False,
            "host": host,
            "command": command,
            "stdout": "",
            "stderr": "",
            "error": "Empty command",
        }
    # Block obvious destructive patterns unless explicitly allowed later
    banned = re.compile(r"\brm\s+-rf\s+/|\bmkfs\b|\bdd\s+if=", re.I)
    if banned.search(command):
        return {
            "ok": False,
            "host": host,
            "command": command,
            "stdout": "",
            "stderr": "",
            "error": "Command blocked by safety filter",
        }

    user = user or os.getenv("SSH_DEFAULT_USER", "root")
    password = os.getenv("SSH_PASSWORD") or None
    pkey = _load_pkey()
    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    try:
        client.connect(
            hostname=host,
            username=user,
            pkey=pkey,
            password=password if not pkey else None,
            timeout=min(timeout, 20),
            allow_agent=bool(pkey),
            look_for_keys=False,
        )
        _stdin, stdout, stderr = client.exec_command(command, timeout=timeout)
        out = stdout.read().decode("utf-8", errors="replace")
        err = stderr.read().decode("utf-8", errors="replace")
        code = stdout.channel.recv_exit_status()
        return {
            "ok": code == 0,
            "host": host,
            "command": command,
            "exit_code": code,
            "stdout": out[-12000:],
            "stderr": err[-4000:],
        }
    except Exception as exc:  # noqa: BLE001
        return {
            "ok": False,
            "host": host,
            "command": command,
            "stdout": "",
            "stderr": "",
            "error": str(exc),
        }
    finally:
        client.close()


SSH_TOOL_SPEC = {
    "type": "function",
    "function": {
        "name": "ssh_run",
        "description": (
            "Execute a shell command on an allowlisted server via SSH. "
            "Use for docker ps, systemctl, df, free, journalctl, etc. "
            "Credentials come from Hub secrets — never ask the user to paste passwords in chat."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "host": {
                    "type": "string",
                    "description": "IP or hostname from the allowlist",
                },
                "command": {
                    "type": "string",
                    "description": "Shell command to run, e.g. docker ps --format '{{.Names}}\\t{{.Status}}'",
                },
                "user": {
                    "type": "string",
                    "description": "SSH user (default root)",
                },
            },
            "required": ["host", "command"],
        },
    },
}


def execute_tool_call(name: str, arguments: dict) -> dict:
    if name == "ssh_run":
        return ssh_run(
            host=str(arguments.get("host") or ""),
            command=str(arguments.get("command") or ""),
            user=arguments.get("user"),
        )
    return {"ok": False, "error": f"Unknown tool: {name}"}
