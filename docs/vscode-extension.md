# VS Code extension (AI Hub Factory)

Sidebar chat + PC bridge. Backend and `/api/v1/devices/jobs/*` contracts are unchanged.

## Supported OS

| OS | Status |
|----|--------|
| **Windows** (`win32`) | Supported (default shell: PowerShell) |
| **Linux** | Supported (bash/sh) |
| **macOS** | Not in `package.json` `os` allowlist — may run experimentally; not CI-certified |

Requires VS Code `^1.90.0`, a trusted workspace for `local_*` tools, and Hub API reachability.

## Architecture (0.5+)

| Module | Role |
|--------|------|
| `src/extension.ts` | Activation, commands, status bar wiring |
| `src/api.ts` | Auth (SecretStorage) + HTTP client |
| `src/bridge.ts` | Job poll / result (Hub devices API) |
| `src/localTools.ts` | `local_*` adapters + device metadata |
| `src/chatPanel.ts` | Webview provider / host actions |
| `src/messages.ts` | Host↔webview contracts + validation |
| `src/markdown.ts` | Safe Markdown + light syntax highlight |
| `src/webviewHtml.ts` | CSP nonce HTML shell |
| `media/webview/panel.css` + `panel.js` | UI assets (theme tokens, Markdown, tools) |
| `src/editReview.ts` | Accept/reject file & hunk |
| `src/version.ts` | **Single** version from `package.json` (device meta) |
| `src/statusBar.ts` | Auth / bridge status (login when signed out) |

Webview: `retainContextWhenHidden`, minimal `localResourceRoots` (`media/webview` only), CSP without `unsafe-inline` scripts, no tokens in DOM. Invite passwords and issued access/refresh pairs go to **clipboard only**.

## UX notes

- Markdown: headings, lists, tables, safe links, fenced code (Copy + Open file:line).
- Tool cards: success/failure + optional duration from `tool_trace`.
- Mode / model / think / agent selects; secondary actions in overflow `⋯`.
- Attachment chip for editor selection before send; Privacy Preview command.
- Busy / Stop / Retry around chat POST (Hub chat is request/response today — not SSE).

## Scripts

```bash
cd apps/vscode-extension
npm install
npm run compile
npm test
npm run package
```

Version **0.5.1** = `package.json` → `src/version.ts` → device heartbeat `extension` field.

## Residual (honest)

| Item | Status |
|------|--------|
| Token streaming (SSE) | Deferred until Hub exposes stream API |
| `@vscode/test-electron` host e2e | Not yet; unit tests cover contracts/Markdown/CSS fixtures |
| TreeViews for projects/MCP | Commands + status bar; native TreeView optional follow-up |
| Full highlight.js themes | Minimal keyword spans only (CSP-safe, no remote CSS) |
