# AI-HUB IDE (separate repository)

The Code - OSS downstream lives in **https://github.com/Ruvik1001/AI-HUB-IDE** — not in this monorepo.

- No full vscode tree here (by design).
- Platform extension for stock VS Code-compatible hosts remains `apps/vscode-extension/` in this repo.
- IDE distribution pins a Code - OSS SHA and bundles/pins an AI-HUB extension build; see that repo’s `UPSTREAM` + `docs/`.
