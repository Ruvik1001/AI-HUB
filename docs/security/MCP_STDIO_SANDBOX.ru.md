# MCP STDIO sandbox и изоляция процессов

**Code:** `packages/mcp_manager/src/ai_hub_mcp_manager/sandbox/` · wired в `sdk_runtime.py`  
**Related:** [MCP_AUTHORIZATION.ru.md](MCP_AUTHORIZATION.ru.md), [OUTBOUND_NETWORK_POLICY.ru.md](OUTBOUND_NETWORK_POLICY.ru.md)

## Ключевой принцип

**Executable allowlist ≠ sandbox.** Разрешённые `python` / `node` / `npx` / `uvx` всё равно могут выполнять произвольный код с host privileges. Production должен ставить untrusted MCP STDIO за isolation boundary (container / microVM / OS sandbox). Host launch — только явно помеченный профиль `trusted_local_dev`.

## Инвентарь запуска процессов

| Path | Location | Isolation |
|------|----------|-----------|
| MCP STDIO | `sdk_runtime` → sandbox adapter | **Этот документ** — production = Docker/Podman |
| MCP HTTP/SSE | `secure_http` | Network policy (без local process) |
| Artifact LibreOffice | `artifact_factory/quality.py` | Trusted worker binary (отдельный hardening backlog) |
| Project indexer `git` | `projects/indexer.py` | Trusted worker binary |
| Voice ffmpeg/whisper | `voice/stt.py`, `tts.py` | Trusted worker binary |
| Demo scripts | `scripts/demo_scenarios.py` | Только dev |
| VS Code local_run | client bridge | На машине разработчика, не на API host |

## Execution profiles

| Profile | Env | Host STDIO | Production container |
|---------|-----|------------|----------------------|
| `production` (default) | `AIHUB_EXECUTION_PROFILE=production` | **Never** | Required; fail closed |
| `test` | `…=test` | Только если `AIHUB_MCP_STDIO_TRUSTED_HOST=1` | Preferred когда задан `sandbox.image` |
| `dev` | `…=dev` | Только если `AIHUB_MCP_STDIO_TRUSTED_HOST=1` | Optional |

Fail closed: если sandbox runtime не может стартовать, hub **не** откатывается на bare host execution.

## Sandbox interface

Независимо от authz `McpManager`:

- `SandboxAdapter.prepare(request) → SandboxLaunchPlan`
- `SandboxAdapter.cleanup(plan)`
- Production: `DockerSandboxAdapter` (Docker или Podman через `AIHUB_SANDBOX_RUNTIME`)
- Dev/test opt-in: `TrustedLocalAdapter` (`runtime=trusted_local_dev`) оборачивает `sandbox.supervisor`

MCP SDK по-прежнему использует `StdioServerParameters`; production оборачивает команду в hardened `docker run …`.

## Production controls

| Control | Implementation |
|---------|----------------|
| Non-root | `--user 65534:65534` |
| No privileged | без `--privileged` |
| No host PID/net | без `--pid=host`; `--network none` по умолчанию |
| No Docker socket / host mounts | только bind ephemeral workspace → `/workspace` |
| Read-only rootfs | `--read-only` + sized `--tmpfs /tmp` |
| CPU / RAM / PIDs / ulimit | `--cpus`, `--memory`, `--pids-limit`, `nofile`, `fsize` |
| Wall-clock timeout | server `timeout` + client read timeout; supervisor для trusted local |
| Network | disabled по умолчанию; bridge только с `allow_network` + `network_owner` |
| Scrubbed env | `env_scrub` — без host secrets; credentials только через broker `env_ref` |
| Image pin | `sandbox.image` должен включать `@sha256:…` или `image_digest` |
| Stdout / tool size | supervisor bounds (trusted local); `_bound_tool_response` для tool JSON |
| Process tree kill | `docker rm -f` / supervisor `killpg` / `taskkill /T` |
| Workspace cleanup | temp dir очищается в `cleanup_stdio_launch` |
| Audit | `hub_id`, `project_id`, `actor_id`, `tool`, `trace_id`, sandbox metadata |

### Credentials broker

**Не** копируйте hub `.env` в MCP process. Используйте:

```json
"sandbox": {
  "credentials": {
    "env": {
      "MCP_TOKEN": { "env_ref": "MCP_FILESYSTEM_TOKEN" }
    }
  }
}
```

Unresolved refs fail closed. `secret_ref` (Vault/SM) зарезервирован и сейчас unsupported (fail closed).

### Approval gate

Enabled STDIO в **production** всегда требует явного invoke approval.  
`config.requires_approval`, `sandbox.requires_approval` и `sandbox.allow_network` также принудительно требуют approval.

## Пример production config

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

Pre-pull и scan images в CI/CD; runtime использует `--pull never`, поэтому выполняется только pinned local digest.

## Deployment requirements

- Linux hosts с Docker 24+ или Podman 4+; nested containers нужны user namespaces / fuse-overlay по ситуации.
- API/worker **не должны** монтировать `/var/run/docker.sock` в untrusted workloads; только hub control plane общается с engine.
- Предпочитайте user namespace remapping; включите seccomp default profile (Docker default). Опционально AppArmor/SELinux: confine hub API и deny docker.sock app containers, которые не control plane.
- Kernel: cgroup v2 рекомендуется для memory/pids accounting.
- Disk: ephemeral workspace под OS temp; мониторьте inode/disk от abuse.
- Orphans после restart API/worker: `docker run --rm` + named `aihub-mcp-*` containers; ops может `docker ps -q --filter name=aihub-mcp- | xargs -r docker rm -f`. Supervisor убивает process groups на SIGTERM.

## Threat model (кратко)

| Threat | Mitigation |
|--------|------------|
| Чтение host filesystem / secrets | Non-root container, без host mounts, scrubbed env |
| Docker escape через socket | Socket не mounted; `--pull never`; без privileged |
| SSRF / lateral network | `--network none` по умолчанию |
| Fork bomb / CPU/RAM DoS | pids/memory/cpu limits |
| Hang / orphan children | wall timeout + tree kill + `--rm` |
| Supply chain | digest pin + registry scan |
| Authz bypass через STDIO | Grants + approval + audit (Prompt 02) |
| Sandbox down → host | Fail closed (`sandbox_unavailable`) |

## Runbook — подозрение на sandbox escape

1. **Contain:** drain MCP STDIO traffic (`enabled_runtime=false` или feature flag); остановите планирование новых invokes.
2. **Preserve evidence:** `docker inspect` / logs для `aihub-mcp-*`; audit rows hub (`mcp.invoke*`) с sandbox metadata; host auth logs.
3. **Kill leftovers:** `docker ps -a --filter name=aihub-mcp-` затем force-remove; проверьте host на неожиданные процессы от hub UID.
4. **Rotate:** credentials, которые могли быть в brokered `env_ref`; hub JWT/DB при подозрении на host compromise.
5. **Patch:** bump base image digest; review seccomp/AppArmor; подтвердите отсутствие regressions docker.sock mount.
6. **Post-incident:** обновите этот threat model; добавьте regression test, если найден новый класс escape.

## Tests

См. `tests/test_mcp_stdio_sandbox.py`: pin/fail-closed, env scrub, docker argv hardening, network default, workspace cleanup, response truncation, supervisor timeout / process-tree kill.