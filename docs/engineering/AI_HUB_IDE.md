# AI-HUB IDE (separate repository)

The Code - OSS downstream lives in **https://github.com/Ruvik1001/AI-HUB-IDE** — not inside this monorepo tree.

**Local checkout (components workspace):**

```text
AI-HUB-COMPONENTS/
├── AI-HUB/       # this platform repo
└── AI-HUB-IDE/   # Code-OSS downstream overlay
```

- No full vscode tree in `AI-HUB/` (by design).
- Platform extension for stock VS Code-compatible hosts remains `apps/vscode-extension/` here.
- IDE distribution pins a Code - OSS SHA and bundles/pins an AI-HUB extension build; see `AI-HUB-IDE/UPSTREAM` + `docs/`.
