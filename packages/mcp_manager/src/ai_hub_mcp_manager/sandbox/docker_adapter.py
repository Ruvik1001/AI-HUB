"""Production Docker/Podman sandbox adapter for MCP STDIO.

Wraps the allowlisted command as ``docker run … image cmd args`` so the MCP SDK
still speaks STDIO to the runtime, while the untrusted server runs inside an
isolated container. Fail closed if the runtime binary is missing.
"""

from __future__ import annotations

import os
import shutil
import tempfile
from pathlib import Path
from typing import Any
from uuid import uuid4

from ai_hub_mcp_manager.errors import McpRuntimeError
from ai_hub_mcp_manager.sandbox.contracts import (
    SandboxLaunchPlan,
    SandboxLaunchRequest,
    limits_from_config,
)
from ai_hub_mcp_manager.sandbox.credentials import resolve_connector_credentials
from ai_hub_mcp_manager.sandbox.env_scrub import merge_sandbox_env
from ai_hub_mcp_manager.sandbox.image_pin import package_pin_metadata, require_pinned_image
from ai_hub_mcp_manager.sandbox.profiles import ExecutionProfile


def _runtime_bin() -> str:
    preferred = (os.getenv("AIHUB_SANDBOX_RUNTIME") or "docker").strip().lower()
    for name in (preferred, "docker", "podman"):
        found = shutil.which(name)
        if found:
            return found
    raise McpRuntimeError(
        "sandbox_unavailable",
        "container runtime not found (docker/podman); refusing host fallback",
        retryable=False,
        details={"runtime": preferred},
    )


def _network_args(config: dict[str, Any]) -> tuple[list[str], str]:
    """Network disabled by default. Narrow bridge only with explicit justification."""
    sb = config.get("sandbox") if isinstance(config.get("sandbox"), dict) else {}
    mode = str(sb.get("network_mode") or "none").strip().lower()
    allow_net = bool(sb.get("allow_network"))
    if mode in {"", "none", "disabled"} or not allow_net:
        return ["--network", "none"], "none"
    if mode == "bridge" and allow_net:
        # Still no host network / no docker.sock; egress filtering is operator CNI responsibility
        owner = str(sb.get("network_owner") or (config.get("egress_allowlist") or {}).get("owner") or "")
        if not owner:
            raise McpRuntimeError(
                "sandbox_network_unjustified",
                "allow_network requires sandbox.network_owner or egress_allowlist.owner",
            )
        return ["--network", "bridge"], "bridge"
    raise McpRuntimeError("sandbox_network_denied", f"network_mode {mode!r} not permitted")


def build_docker_run_argv(
    *,
    runtime_bin: str,
    image: str,
    command: str,
    args: list[str],
    workspace: Path,
    limits,
    network_argv: list[str],
    env: dict[str, str],
    container_name: str,
) -> list[str]:
    """Construct a hardened ``docker run`` argv (no shell)."""
    mem = f"{int(limits.memory_mb)}m"
    argv: list[str] = [
        runtime_bin,
        "run",
        "--rm",
        "-i",
        "--name",
        container_name,
        "--user",
        "65534:65534",  # nobody
        "--read-only",
        "--tmpfs",
        f"/tmp:rw,noexec,nosuid,size={int(limits.disk_mb)}m,mode=1777",
        "--mount",
        f"type=bind,source={workspace},target=/workspace",
        "--workdir",
        "/workspace",
        "--cap-drop",
        "ALL",
        "--security-opt",
        "no-new-privileges:true",
        "--pids-limit",
        str(int(limits.pids)),
        "--memory",
        mem,
        "--memory-swap",
        mem,
        "--cpus",
        str(limits.cpu_cpus),
        "--ulimit",
        f"nofile={int(limits.open_files)}:{int(limits.open_files)}",
        "--ulimit",
        f"fsize={int(limits.file_size_mb) * 1024 * 1024}",
        # Never mount docker.sock, host PID, or privileged
        "--pull",
        "never",  # image must already be present / pre-pulled by ops with digest
    ]
    argv.extend(network_argv)
    for k, v in env.items():
        argv.extend(["-e", f"{k}={v}"])
    argv.append(image)
    # Inner command: path as seen inside container when using pinned image with tools baked in.
    # For images that expect the MCP server as ENTRYPOINT, command may be empty → use image entrypoint.
    if command:
        argv.append(command)
        argv.extend(args)
    else:
        argv.extend(args)
    return argv


class DockerSandboxAdapter:
    """Production adapter: container isolation, fail closed."""

    name = "docker"

    def __init__(self, *, profile: ExecutionProfile):
        self.profile = profile

    def prepare(self, request: SandboxLaunchRequest) -> SandboxLaunchPlan:
        config = dict(request.config or {})
        runtime_bin = _runtime_bin()
        image = require_pinned_image(config)
        limits = limits_from_config(config)
        network_argv, network_mode = _network_args(config)

        # Timeout from config / limits
        wall = float(config.get("timeout") or limits.wall_clock_seconds)
        limits = type(limits)(
            **{
                **limits.__dict__,
                "wall_clock_seconds": wall,
            }
        )

        workspace = Path(tempfile.mkdtemp(prefix="aihub-mcp-sbx-"))
        try:
            # Temp bind-mount for container nobody uid; sticky world-writable by design.
            os.chmod(workspace, 0o1777)  # nosec B103
        except OSError:
            pass

        broker_env = resolve_connector_credentials(config)
        # Inside container PATH should come from image; do not inherit host PATH secrets surface
        env = merge_sandbox_env(
            config_env=config.get("env") if isinstance(config.get("env"), dict) else None,
            broker_env=broker_env,
            extra={
                "HOME": "/workspace",
                "TMPDIR": "/tmp",
                "AIHUB_SANDBOX": "1",
                "AIHUB_SANDBOX_RUNTIME": self.name,
            },
            inherit_host=False,
        )
        # Minimal PATH for common images
        env.setdefault("PATH", "/usr/local/bin:/usr/bin:/bin")
        env.setdefault("LANG", "C.UTF-8")

        # Inner command: prefer sandbox.inner_command else original allowlisted command basename
        sb = config.get("sandbox") if isinstance(config.get("sandbox"), dict) else {}
        inner_cmd = str(sb.get("inner_command") or Path(request.command).name or request.command)
        inner_args = [str(a) for a in request.args]

        container_name = f"aihub-mcp-{uuid4().hex[:12]}"
        argv = build_docker_run_argv(
            runtime_bin=runtime_bin,
            image=image,
            command=inner_cmd,
            args=inner_args,
            workspace=workspace,
            limits=limits,
            network_argv=network_argv,
            env=env,
            container_name=container_name,
        )
        # Env already passed via -e; do not also pass host env to docker CLI child
        docker_child_env = merge_sandbox_env(
            config_env=None,
            broker_env=None,
            extra={"PATH": os.environ.get("PATH", "/usr/bin:/bin")},
            inherit_host=False,
        )

        return SandboxLaunchPlan(
            command=argv[0],
            args=argv[1:],
            env=docker_child_env,
            runtime=self.name,
            profile=self.profile.value,
            workspace_dir=workspace,
            image=image,
            network_mode=network_mode,
            limits=limits,
            owns_workspace=True,
            metadata={
                "container_name": container_name,
                "package_pins": package_pin_metadata(config),
                "hub_id": request.hub_id,
                "tenant_id": request.tenant_id,
                "project_id": request.project_id,
                "actor_id": request.actor_id,
                "tool": request.tool,
                "trace_id": request.trace_id,
                "server_id": request.server_id,
                "privileged": False,
                "host_pid": False,
                "host_network": False,
                "docker_socket": False,
            },
        )

    def cleanup(self, plan: SandboxLaunchPlan) -> None:
        # Best-effort: remove named container if still around, wipe workspace
        name = (plan.metadata or {}).get("container_name")
        if name:
            bin_path = plan.command
            try:
                import subprocess

                subprocess.run(
                    [bin_path, "rm", "-f", str(name)],
                    check=False,
                    capture_output=True,
                    timeout=15,
                )
            except Exception:  # noqa: BLE001
                pass
        _wipe_workspace(plan.workspace_dir)


def _wipe_workspace(path: Path | None) -> None:
    if not path:
        return
    try:
        import shutil

        shutil.rmtree(path, ignore_errors=True)
    except Exception:  # noqa: BLE001
        pass
