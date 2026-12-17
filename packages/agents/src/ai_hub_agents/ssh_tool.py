"""Allowlisted SSH execution for Operator Mode (credentials from Hub secrets, never from chat)."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

import paramiko

from ai_hub_agents.approvals import (
    ApprovalStoreUnavailable,
    create_pending,
    is_hard_banned,
)
from ai_hub_agents.op_categories import OpCategory, classify_command, requires_approval

# Instance hosts come from SSH_ALLOWLIST env — never hardcode production IPs in git.
DEFAULT_ALLOWLIST = [
    "127.0.0.1",
    "localhost",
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
    if is_hard_banned(command):
        return {
            "ok": False,
            "host": host,
            "command": command,
            "stdout": "",
            "stderr": "",
            "error": "Command blocked by hard safety filter (catastrophic)",
        }

    from ai_hub_core.env_safety import assert_ssh_production_safe, is_production

    if is_production():
        # Force strict host keys in production regardless of env typo.
        os.environ["SSH_STRICT_HOST_KEY"] = "1"
        viol = assert_ssh_production_safe()
        if viol:
            return {
                "ok": False,
                "host": host,
                "command": command,
                "stdout": "",
                "stderr": "",
                "error": "production_ssh_policy",
                "violations": viol,
            }

    user = (user or os.getenv("SSH_DEFAULT_USER") or "aihub").strip()
    if user == "root" and os.getenv("SSH_ALLOW_ROOT", "").strip() not in {"1", "true", "yes"}:
        return {
            "ok": False,
            "host": host,
            "command": command,
            "stdout": "",
            "stderr": "",
            "error": "SSH as root is disabled; set SSH_DEFAULT_USER or SSH_ALLOW_ROOT=1",
        }
    password = os.getenv("SSH_PASSWORD") or None
    pkey = _load_pkey()
    client = paramiko.SSHClient()
    strict = os.getenv("SSH_STRICT_HOST_KEY", "1").strip().lower() not in {"0", "false", "no"}
    known = os.getenv("SSH_KNOWN_HOSTS", "").strip()
    if known and Path(known).exists():
        client.load_host_keys(known)
    else:
        client.load_system_host_keys()
    if strict:
        client.set_missing_host_key_policy(paramiko.RejectPolicy())
    else:
        # Dev-only escape hatch — never default in production compose.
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


STRUCTURED_SSH_OPS: dict[str, tuple[str, ...]] = {
    "ssh_docker_ps": ("docker", "ps", "-a", "--format", "{{.Names}}\t{{.Status}}"),
    "ssh_docker_images": ("docker", "images", "--format", "{{.Repository}}:{{.Tag}}\t{{.ID}}"),
    "ssh_df": ("df", "-h"),
    "ssh_free": ("free", "-m"),
    "ssh_uptime": ("uptime"),
    "ssh_systemctl_status": ("systemctl", "status", "--no-pager"),  # + unit arg
}


def _argv_command(parts: tuple[str, ...]) -> str:
    # Fixed tokens only — no shell metacharacters from model.
    return " ".join(parts)


SSH_TOOL_SPEC = {
    "type": "function",
    "function": {
        "name": "ssh_run",
        "description": (
            "LEGACY free-form SSH (disabled unless AIHUB_SSH_FREEFORM=1). "
            "Prefer structured tools: ssh_docker_ps, ssh_df, ssh_free, ssh_uptime, "
            "ssh_systemctl_status. Destructive free-form still needs approval."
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
                    "description": "Shell command (only if AIHUB_SSH_FREEFORM=1)",
                },
                "user": {
                    "type": "string",
                    "description": "SSH user (default from SSH_DEFAULT_USER, not root)",
                },
            },
            "required": ["host", "command"],
        },
    },
}


def _structured_ssh(name: str, arguments: dict) -> dict:
    host = str(arguments.get("host") or "")
    user = arguments.get("user")
    base = STRUCTURED_SSH_OPS.get(name)
    if not base:
        return {"ok": False, "error": f"unknown structured op {name}"}
    parts = list(base)
    if name == "ssh_systemctl_status":
        unit = str(arguments.get("unit") or "").strip()
        if not unit or not unit.replace("-", "").replace(".", "").replace("@", "").isalnum():
            return {"ok": False, "error": "invalid_or_missing_unit"}
        parts = ["systemctl", "status", unit, "--no-pager"]
    cmd = _argv_command(tuple(parts))
    out = ssh_run(host=host, command=cmd, user=user)
    out["structured_op"] = name
    out["category"] = "read_only"
    return out


def execute_tool_call(
    name: str,
    arguments: dict,
    *,
    user_id: str | None = None,
    hub_id: str | None = None,
    channel: str = "telegram",
    approved: bool = False,
    abort_check=None,
    role: str = "member",
    operator_mode: bool = False,
    granted_tools: list[str] | None = None,
) -> dict:
    from ai_hub_core.env_safety import assert_ssh_production_safe

    from ai_hub_agents.policy_engine import Decision, PolicyRequest, evaluate

    if name.startswith("ssh") or name == "ssh_run":
        viol = assert_ssh_production_safe()
        if viol:
            return {"ok": False, "error": "production_ssh_policy", "violations": viol}

    policy = evaluate(
        PolicyRequest(
            hub_id=str(hub_id or ""),
            user_id=str(user_id or ""),
            role=role,
            tool=name,
            command=str((arguments or {}).get("command") or ""),
            operator_mode=operator_mode,
            granted_tools=granted_tools,
        )
    )
    if policy.decision == Decision.DENY:
        return {
            "ok": False,
            "error": "policy_denied",
            "reason": policy.reason,
            "category": policy.category,
        }
    needs_policy_approval = policy.decision == Decision.REQUIRE_APPROVAL and not approved

    if name == "doc_create":
        from ai_hub_agents.doc_tool import doc_create

        if not user_id or not hub_id:
            return {"ok": False, "error": "doc_create needs user context"}
        return doc_create(
            hub_id=hub_id,
            user_id=user_id,
            format=str(arguments.get("format") or "md"),
            filename=arguments.get("filename"),
            title=arguments.get("title"),
            content=arguments.get("content"),
            slides=arguments.get("slides") if isinstance(arguments.get("slides"), list) else None,
            theme=arguments.get("theme") if isinstance(arguments.get("theme"), dict) else None,
            meta=arguments.get("meta") if isinstance(arguments.get("meta"), dict) else None,
            rows=arguments.get("rows") if isinstance(arguments.get("rows"), list) else None,
            sections=arguments.get("sections") if isinstance(arguments.get("sections"), list) else None,
        )

    if name == "hub_file_write":
        from ai_hub_agents.doc_tool import hub_file_write

        if not user_id or not hub_id:
            return {"ok": False, "error": "hub_file_write needs user context"}
        return hub_file_write(
            hub_id=hub_id,
            user_id=user_id,
            content=str(arguments.get("content") or ""),
            file_id=arguments.get("file_id"),
            filename=arguments.get("filename"),
            content_type=arguments.get("content_type"),
        )

    if name == "skills_list":
        from ai_hub_skills.catalog import SkillCatalog

        return {"ok": True, "skills": SkillCatalog().summarize()}

    if name == "skills_apply":
        from ai_hub_skills.catalog import SkillCatalog

        ids = arguments.get("skill_ids") or arguments.get("skills") or []
        if isinstance(ids, str):
            ids = [ids]
        cat = SkillCatalog()
        unknown = [i for i in ids if not cat.get(str(i))]
        return {
            "ok": True,
            "applied": [str(i) for i in ids if cat.get(str(i))],
            "unknown": unknown,
            "instructions": cat.bind([str(i) for i in ids]),
        }

    if name == "web_fetch":
        from ai_hub_agents.web_tool import web_fetch

        return web_fetch(
            url=str(arguments.get("url") or ""),
            max_chars=arguments.get("max_chars") or 14000,
        )

    if name == "media_fetch":
        from ai_hub_agents.media_tool import resolve_image

        if not user_id or not hub_id:
            return {"ok": False, "error": "media_fetch needs user context"}
        persist = arguments.get("persist")
        if persist is None:
            persist = bool(arguments.get("url") or arguments.get("b64"))
        got = resolve_image(
            hub_id=hub_id,
            user_id=user_id,
            file_id=arguments.get("file_id"),
            url=arguments.get("url"),
            b64=arguments.get("b64"),
            persist=bool(persist),
            filename=str(arguments.get("filename") or "image.png"),
        )
        if not got.get("ok"):
            return got
        # Do not echo raw bytes to the LLM
        return {
            "ok": True,
            "file_id": got.get("file_id"),
            "url": got.get("url"),
            "ext": got.get("ext"),
            "content_type": got.get("content_type"),
            "size": got.get("size"),
            "filename": got.get("filename"),
            "hint": "Pass file_id into doc_create theme.logo_file_id or slides[].image_file_id",
        }

    if name == "brand_extract":
        from ai_hub_agents.media_tool import brand_extract

        if not user_id or not hub_id:
            return {"ok": False, "error": "brand_extract needs user context"}
        return brand_extract(
            str(arguments.get("url") or ""),
            hub_id=hub_id,
            user_id=user_id,
            max_logos=int(arguments.get("max_logos") or 4),
        )

    if name == "media_search":
        from ai_hub_agents.media_tool import media_search

        if not user_id or not hub_id:
            return {"ok": False, "error": "media_search needs user context"}
        return media_search(
            str(arguments.get("query") or ""),
            hub_id=hub_id,
            user_id=user_id,
            limit=int(arguments.get("limit") or 4),
            persist=bool(arguments["persist"]) if "persist" in arguments else True,
        )

    if name == "http_request":
        from ai_hub_agents.http_tool import http_request

        return http_request(
            url=str(arguments.get("url") or ""),
            method=str(arguments.get("method") or "GET"),
            headers=arguments.get("headers") if isinstance(arguments.get("headers"), dict) else None,
            body=arguments.get("body"),
            json_body=arguments.get("json"),
            max_chars=arguments.get("max_chars") or 16000,
            save_as=arguments.get("save_as"),
            hub_id=hub_id,
            user_id=user_id,
            allow_private=bool(arguments.get("_allow_private")),
        )

    if name in {
        "local_read",
        "local_write",
        "local_list",
        "local_run",
        "local_grep",
        "local_glob",
        "local_tree",
        "local_apply_patch",
        "device_deliver",
    }:
        from ai_hub_agents.local_jobs import run_local_tool

        if not user_id or not hub_id:
            return {"ok": False, "error": "local tools need user context"}
        return run_local_tool(
            name,
            arguments,
            user_id=user_id,
            hub_id=hub_id,
            abort_check=abort_check,
        )

    if name == "hub_file_read":
        from ai_hub_agents.files_store import load_bytes, read_for_llm

        if not user_id or not hub_id:
            return {"ok": False, "error": "hub_file_read needs user context"}
        fid = str(arguments.get("file_id") or "")
        text_mode = bool(arguments.get("as_text", True))
        if text_mode:
            return read_for_llm(
                hub_id,
                user_id,
                fid,
                max_chars=int(arguments.get("max_chars") or 20000),
            )
        packed = load_bytes(hub_id, user_id, fid)
        if not packed:
            return {"ok": False, "error": "file not found"}
        meta, data = packed
        import base64

        return {
            "ok": True,
            "file_id": meta["id"],
            "filename": meta["filename"],
            "content_type": meta["content_type"],
            "size": meta["size"],
            "base64": base64.b64encode(data[: 2_000_000]).decode("ascii"),
        }

    # Structured SSH ops — fixed argv, no shell interpolation.
    if name in STRUCTURED_SSH_OPS:
        return _structured_ssh(name, arguments)

    if name != "ssh_run":
        return {"ok": False, "error": f"Unknown tool: {name}"}

    host = str(arguments.get("host") or "")
    command = str(arguments.get("command") or "")
    user = arguments.get("user")

    # Free-form shell disabled unless explicitly enabled (Operator advanced).
    if os.getenv("AIHUB_SSH_FREEFORM", "").strip() not in {"1", "true", "yes"}:
        return {
            "ok": False,
            "host": host,
            "command": command,
            "error": "freeform_ssh_disabled",
            "hint": "Use structured ops (ssh_docker_ps, ssh_systemctl_status, …) "
            "or set AIHUB_SSH_FREEFORM=1 for allowlisted free-form with approval",
        }

    category = classify_command(command)
    if category == OpCategory.BANNED or is_hard_banned(command):
        return {
            "ok": False,
            "host": host,
            "command": command,
            "category": category.value,
            "error": "Command blocked by hard safety filter",
        }

    if (needs_policy_approval or requires_approval(category)) and not approved:
        if not user_id or not hub_id:
            return {
                "ok": False,
                "host": host,
                "command": command,
                "category": category.value,
                "needs_approval": True,
                "error": "Command requires approval, but no user context",
            }
        try:
            pending = create_pending(
                user_id=user_id,
                hub_id=hub_id,
                tool="ssh_run",
                host=host,
                command=command,
                channel=channel,
                meta={"user": user, "category": category.value},
                require_durable=True,
            )
        except ApprovalStoreUnavailable as exc:
            return {
                "ok": False,
                "host": host,
                "command": command,
                "category": category.value,
                "error": str(exc),
            }
        return {
            "ok": False,
            "needs_approval": True,
            "approval_id": pending.id,
            "host": host,
            "command": command,
            "category": category.value,
            "error": "Waiting for user approval",
        }

    result = ssh_run(host=host, command=command, user=user)
    result["category"] = category.value
    return result
