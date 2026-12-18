# Local execution / PC bridge — threat model

**Status:** beta hardening (Prompt 05). Production profile has **no arbitrary host shell** path.

## Assets

| Asset | Notes |
|-------|--------|
| Developer workstation | Source, secrets in env, SSH keys, cloud creds |
| Workspace folder | Explicitly attached VS Code folder = trust boundary |
| Hub API | Issues device jobs; must not expand into silent RCE |
| Extension + local-bridge | Execute only allowlisted ops inside root |

## Adversaries

1. Malicious / confused LLM tool call (`local_run` with destructive command).
2. Compromised Hub or MITM forging device jobs.
3. Malicious workspace content (symlink, UNC, archive path tricks).
4. Stolen JWT used to enqueue jobs to a still-polling extension.

## Controls

| Threat | Control |
|--------|---------|
| Command injection via shell string | Typed `local_exec` argv catalog; free-form shell disabled when `aihub.executionProfile=production` |
| Regex deny-list bypass | Deny-lists removed as security boundary; catalog + approval |
| Env secret leak to child | `envScrub` allowlist; deny TOKEN/SECRET/AWS_/OPENAI_/… |
| Path traversal / symlink / UNC / drive trick | `resolveInWorkspace` / `LocalWorkspaceFS` |
| Silent write to user tree (Agent) | Staging under `.aihub/staging/`; Accept applies; Reject discards |
| Approval bypass via tool call | High-risk ops + interactive shell require VS Code modal |
| Unknown job / message types | Bridge allowlist; protocol `v` + size limit; reject unknown |
| Bridge bind on LAN | Localhost-only bind policy; short-lived HMAC tokens |
| Replay of bridge token | Nonce set on verify |
| Child hang / flood | Timeout, output cap, process-tree kill |

## Non-goals (honest)

- Full microVM isolation of every local tool (use Hub coding sandbox for untrusted code).
- Stopping a user who explicitly enables trusted shell in `dev` and clicks Allow.
- Hub-side PendingApproval UI fully replacing VS Code modals (R-19 partially mitigated by client modal).

## Operator guidance

1. Keep `aihub.executionProfile=production` (default).
2. Do not set `aihub.allowTrustedShell` unless investigating with eyes on every prompt.
3. Review Agent staging diffs before Accept All.
4. Treat bridge online + Agent mode as elevated — same as approving terminal commands.

See also: [privacy.md](../privacy.md), [MCP_SECURITY.md](MCP_SECURITY.md).
