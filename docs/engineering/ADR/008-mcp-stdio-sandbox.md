# ADR-008: MCP STDIO sandbox boundary

- **Context:** Prompt 04 / baseline R-05, R-17. Executable allowlist alone does not isolate untrusted MCP STDIO servers from host files, secrets, network, or process namespace.
- **Decision:** Introduce a sandbox adapter interface independent of `McpManager`. Production launches STDIO only via container runtime (`DockerSandboxAdapter`) with pinned digests, scrubbed env, resource limits, network-none by default, and fail-closed behavior (no host fallback). Host execution is an explicit `trusted_local_dev` profile requiring `AIHUB_EXECUTION_PROFILE=dev|test` and `AIHUB_MCP_STDIO_TRUSTED_HOST=1`.
- **Consequences:** Operators must build/pull/scan MCP images and set `sandbox.image@sha256:…` before enabling runtime. Local demos need the trusted-host flag. Approval is mandatory for production STDIO invokes.
