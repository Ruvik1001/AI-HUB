# MCP STDIO sandbox & process isolation

**Code:** `packages/mcp_manager/src/ai_hub_mcp_manager/sandbox/` · wired in `sdk_runtime.py`  
**Related:** [MCP_AUTHORIZATION.md](MCP_AUTHORIZATION.md), [OUTBOUND_NETWORK_POLICY.md](OUTBOUND_NETWORK_POLICY.md)

## Key principle

**Executable allowlist ≠ sandbox.** Allowed `python` / `node` / `npx` / `uvx` can still run arbitrary code with host privileges. Production must place untrusted MCP STDIO behind an isolation boundary (container / microVM / OS sandbox). Host launch is only the explicitly marked `trusted_local_dev` profile.

## Process launch inventory

| Path | Location | Isolation |
|------|----------|-----------|
| MCP STDIO | `sdk_runtime` → sandbox adapter | **This document** — production = Docker/Podman |
| MCP HTTP/SSE | `secure_http` | Network policy (no local process) |
| Artifact LibreOffice | `artifact_factory/quality.py` | Trusted worker binary (separate hardening backlog) |
| Project indexer `git` | `projects/indexer.py` | Trusted worker binary |
| Voice ffmpeg/whisper | `voice/stt.py`, `tts.py` | Trusted worker binary |
| Demo scripts | `scripts/demo_scenarios.py` | Dev only |
| VS Code local_run | client bridge | Runs on developer machine, not API host |

## Execution profiles

| Profile | Env | Host STDIO | Production container |
|---------|-----|------------|----------------------|
| `production` (default) | `AIHUB_EXECUTION_PROFILE=production` | **Never** | Required; fail closed |
| `test` | `…=test` | Only if `AIHUB_MCP_STDIO_TRUSTED_HOST=1` | Preferred when `sandbox.image` set |
| `dev` | `…=dev` | Only if `AIHUB_MCP_STDIO_TRUSTED_HOST=1` | Optional |

Fail closed: if the sandbox runtime cannot start, the hub **does not** fall back to bare host execution.

## Sandbox interface

Independent of `McpManager` authz:

- `SandboxAdapter.prepare(request) → SandboxLaunchPlan`
- `SandboxAdapter.cleanup(plan)`
- Production: `DockerSandboxAdapter` (Docker or Podman via `AIHUB_SANDBOX_RUNTIME`)
- Dev/test opt-in: `TrustedLocalAdapter` (`runtime=trusted_local_dev`) wrapping `sandbox.supervisor`

The MCP SDK still uses `StdioServerParameters`; production wraps the command as hardened `docker run …`.

## Production controls

| Control | Implementation |
|---------|----------------|
| Non-root | `--user 65534:65534` |
| No privileged | no `--privileged` |
| No host PID/net | no `--pid=host`; `--network none` default |
| No Docker socket / host mounts | only bind of ephemeral workspace → `/workspace` |
| Read-only rootfs | `--read-only` + sized `--tmpfs /tmp` |
| CPU / RAM / PIDs / ulimit | `--cpus`, `--memory`, `--pids-limit`, `nofile`, `fsize` |
| Wall-clock timeout | server `timeout` + client read timeout; supervisor for trusted local |
| Network | disabled by default; bridge only with `allow_network` + `network_owner` |
| Scrubbed env | `env_scrub` — no host secrets; credentials via broker `env_ref` only |
| Image pin | `sandbox.image` must include `@sha256:…` or `image_digest` |
| Stdout / tool size | supervisor bounds (trusted local); `_bound_tool_response` for tool JSON |
| Process tree kill | `docker rm -f` / supervisor `killpg` / `taskkill /T` |
| Workspace cleanup | temp dir wiped in `cleanup_stdio_launch` |
| Audit | `hub_id`, `project_id`, `actor_id`, `tool`, `trace_id`, sandbox metadata |

### Credentials broker

Do **not** copy hub `.env` into the MCP process. Use:

```json
"sandbox": {
  "credentials": {
    "env": {
      "MCP_TOKEN": { "env_ref": "MCP_FILESYSTEM_TOKEN" }
    }
  }
}
```

Unresolved refs fail closed. `secret_ref` (Vault/SM) is reserved and currently unsupported (fail closed).

### Approval gate

Enabled STDIO in **production** always requires explicit invoke approval.  
`config.requires_approval`, `sandbox.requires_approval`, and `sandbox.allow_network` also force approval.

## Example production config

```json
{
  "transport": "stdio",
  "enabled_runtime": true,
  "command": "npx",
  "args": ["-y", "@modelcontextprotocol/server-filesystem", "/workspace"],
  "timeout": 45,
  "requires_approval": true,
  "sandbox": {
    "runtime": "docker",
    "image": "ghcr.io/org/aihub-mcp-filesystem@sha256:0123…abcd",
    "inner_command": "npx",
    "network_mode": "none",
    "limits": {
      "cpu_cpus": 0.5,
      "memory_mb": 256,
      "pids": 64,
      "disk_mb": 128,
      "wall_clock_seconds": 45
    },
    "package_pins": {
      "@modelcontextprotocol/server-filesystem": "2024.11.0"
    }
  }
}
```

Pre-pull and scan images in CI/CD; runtime uses `--pull never` so only the pinned local digest runs.

## Deployment requirements

- Linux hosts with Docker 24+ or Podman 4+; nested containers need user namespaces / fuse-overlay as applicable.
- API/worker **must not** mount `/var/run/docker.sock` into untrusted workloads; only the hub control plane talks to the engine.
- Prefer user namespace remapping; enable seccomp default profile (Docker default). Optional AppArmor/SELinux: confine hub API and deny docker.sock to app containers that are not the control plane.
- Kernel: cgroup v2 recommended for memory/pids accounting.
- Disk: ephemeral workspace under OS temp; monitor inode/disk for abuse.
- Orphans after API/worker restart: `docker run --rm` + named `aihub-mcp-*` containers; ops can `docker ps -q --filter name=aihub-mcp- | xargs -r docker rm -f`. Supervisor kills process groups on SIGTERM.

## Threat model (summary)

| Threat | Mitigation |
|--------|------------|
| Read host filesystem / secrets | Non-root container, no host mounts, scrubbed env |
| Docker escape via socket | Socket not mounted; `--pull never`; no privileged |
| SSRF / lateral network | `--network none` default |
| Fork bomb / CPU/RAM DoS | pids/memory/cpu limits |
| Hang / orphan children | wall timeout + tree kill + `--rm` |
| Supply chain | digest pin + registry scan |
| Authz bypass via STDIO | Grants + approval + audit (Prompt 02) |
| Sandbox down → host | Fail closed (`sandbox_unavailable`) |

## Runbook — suspected sandbox escape

1. **Contain:** drain MCP STDIO traffic (`enabled_runtime=false` or feature flag); stop scheduling new invokes.
2. **Preserve evidence:** `docker inspect` / logs for `aihub-mcp-*`; hub audit rows (`mcp.invoke*`) with sandbox metadata; host auth logs.
3. **Kill leftovers:** `docker ps -a --filter name=aihub-mcp-` then force-remove; check host for unexpected processes spawned from hub UID.
4. **Rotate:** credentials that could have been in brokered `env_ref`s; hub JWT/DB if host compromise suspected.
5. **Patch:** bump base image digest; review seccomp/AppArmor; confirm no docker.sock mount regressions.
6. **Post-incident:** update this threat model; add regression test if a new escape class was found.

## Tests

See `tests/test_mcp_stdio_sandbox.py`: pin/fail-closed, env scrub, docker argv hardening, network default, workspace cleanup, response truncation, supervisor timeout / process-tree kill.
