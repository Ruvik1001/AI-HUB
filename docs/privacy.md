# Privacy & VS Code bridge

Local project files stay on the user machine. The Hub never mounts the host disk or clones local trees by default.

## Context path

```mermaid
sequenceDiagram
  participant VS as VS_Code
  participant LB as Local_Bridge
  participant API as Hub_API
  participant LLM as LiteLLM
  VS->>LB: read/search/patch allowlisted paths
  LB-->>VS: snippets redacted
  VS->>API: question + minimal context
  API->>LLM: prompt without secrets
  Note over LB: .env pem secrets blocked
```

![VS Code privacy path](assets/vscode-privacy.svg)

## Policies

- `upload_mode`: `none` | `snippets` | `opt_in_memory`
- Default ignore: `.env*`, `**/secrets/**`, `**/*.pem`, credential patterns
- No long-term Memory write of local code without explicit consent
- UI preview of “what will be sent” before first request in a session
- Audit: IDE context disclosures logged (paths/sizes, not secret values)

## Operator Mode

Owner-only. Does **not** disable isolation, Git secret rules, or local-bridge redaction. Extends tool allowlist within a predeclared target allowlist only.
