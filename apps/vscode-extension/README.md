# AI Hub Factory (VS Code)

Sidebar continuum chat + PC bridge for [AI Hub Factory](https://github.com).

- **Version:** see `package.json` (single source of truth for device metadata)
- **OS:** Windows and Linux (`package.json` `os`); macOS experimental
- **Docs:** [docs/vscode-extension.md](../../docs/vscode-extension.md) · [RU](../../docs/vscode-extension.ru.md)

## Develop

```bash
npm install
npm run compile
npm test
npm run package
```

Auth tokens live in SecretStorage — never in the webview.
