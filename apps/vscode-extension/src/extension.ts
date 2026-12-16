import * as vscode from "vscode";

const DENY = [".env", ".pem", "secrets"];

export function activate(context: vscode.ExtensionContext) {
  context.subscriptions.push(
    vscode.commands.registerCommand("aihub.chat", async () => {
      const cfg = vscode.workspace.getConfiguration("aihub");
      const apiUrl = cfg.get<string>("apiUrl") || "http://localhost:8000";
      const token = cfg.get<string>("token") || "";
      const question = await vscode.window.showInputBox({ prompt: "Ask AI Hub" });
      if (!question) return;
      const editor = vscode.window.activeTextEditor;
      const selection = editor?.document.getText(editor.selection) || "";
      const path = editor?.document.fileName || "";
      if (DENY.some((d) => path.toLowerCase().includes(d))) {
        vscode.window.showWarningMessage("Blocked sensitive path from context.");
        return;
      }
      const res = await fetch(`${apiUrl}/api/v1/chat`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({
          message: selection ? `${question}\n\n\`\`\`\n${selection.slice(0, 2000)}\n\`\`\`` : question,
          session_mode: "ask",
          channel: "vscode",
        }),
      });
      const data = (await res.json()) as { reply?: string; detail?: string };
      vscode.window.showInformationMessage(data.reply || data.detail || "No reply");
    }),
    vscode.commands.registerCommand("aihub.attachWorkspace", async () => {
      const folder = vscode.workspace.workspaceFolders?.[0]?.uri.fsPath;
      if (!folder) {
        vscode.window.showErrorMessage("No workspace folder");
        return;
      }
      const cfg = vscode.workspace.getConfiguration("aihub");
      const apiUrl = cfg.get<string>("apiUrl") || "http://localhost:8000";
      const token = cfg.get<string>("token") || "";
      const name = await vscode.window.showInputBox({ prompt: "Project name", value: "local-workspace" });
      await fetch(`${apiUrl}/api/v1/projects`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({
          name: name || "local-workspace",
          mode: "local",
          local_alias: folder,
          upload_mode: cfg.get("uploadMode") || "snippets",
        }),
      });
      vscode.window.showInformationMessage(`Attached local project (metadata only): ${folder}`);
    }),
    vscode.commands.registerCommand("aihub.privacyPreview", async () => {
      const cfg = vscode.workspace.getConfiguration("aihub");
      const apiUrl = cfg.get<string>("apiUrl") || "http://localhost:8000";
      const token = cfg.get<string>("token") || "";
      const editor = vscode.window.activeTextEditor;
      if (!editor) return;
      const path = editor.document.fileName;
      const content = editor.document.getText().slice(0, 1500);
      const res = await fetch(`${apiUrl}/api/v1/bridge/preview`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({
          allow_roots: [vscode.workspace.workspaceFolders?.[0]?.uri.fsPath].filter(Boolean),
          snippets: [{ path, content }],
        }),
      });
      const data = await res.json();
      vscode.window.showInformationMessage(`Privacy preview chars: ${JSON.stringify(data.total_chars)}`);
    })
  );
}

export function deactivate() {}
