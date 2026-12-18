import * as path from "path";
import * as vscode from "vscode";
import {
  api,
  cfg,
  clearTokens,
  ensureToken,
  hasRefresh,
  importTokenPair,
  initAuth,
  loadStoredAuth,
  loginWithPassword,
  token,
  tryRefresh,
} from "./api";
import {
  bridgeHeartbeat,
  setBridgeChat,
  setBridgeExtensionPath,
  setBridgeStatusListener,
  startPolling,
  stopPolling,
} from "./bridge";
import { ChatViewProvider } from "./chatPanel";
import {
  acceptAllEdits,
  acceptEdit,
  clearEdits,
  rejectAllEdits,
  rejectEdit,
} from "./editReview";
import { currentDeviceMeta, pushPendingEdits } from "./localTools";
import { pathLooksSensitive } from "./paths";
import { initStatusBar, setAuthStatus, setBridgeStatus } from "./statusBar";
import { extensionVersion } from "./version";

const CONV_KEY = "aihub.conversationId";

function workspaceRoot(): string | undefined {
  return vscode.workspace.workspaceFolders?.[0]?.uri.fsPath;
}

export function activate(context: vscode.ExtensionContext) {
  initAuth(context);
  setBridgeExtensionPath(context.extensionPath);
  initStatusBar(context);
  context.subscriptions.push({ dispose: stopPolling });

  const output = vscode.window.createOutputChannel("AI Hub");
  context.subscriptions.push(output);

  const getConv = () => context.workspaceState.get<string>(CONV_KEY);
  const setConv = (id: string | undefined) => context.workspaceState.update(CONV_KEY, id);

  const chatProvider = new ChatViewProvider(context, { getConv, setConv });
  setBridgeChat(chatProvider);
  setBridgeStatusListener((online, detail) => setBridgeStatus(online, detail));

  context.subscriptions.push(
    vscode.window.registerWebviewViewProvider(ChatViewProvider.viewType, chatProvider, {
      webviewOptions: { retainContextWhenHidden: true },
    })
  );

  void (async () => {
    await loadStoredAuth();
    if (token() && hasRefresh()) {
      await tryRefresh();
    }
    setAuthStatus(!!token(), `v${extensionVersion(context.extensionPath)}`);
    startPolling();
    chatProvider.post({ type: "noop" });
  })();

  const pushEdits = () => pushPendingEdits(chatProvider);

  context.subscriptions.push(
    vscode.commands.registerCommand("aihub.login", async () => {
      chatProvider.reveal();
      const email = await vscode.window.showInputBox({
        prompt: "Email Hub",
        placeHolder: "you@example.com",
        ignoreFocusOut: true,
      });
      if (!email) return;
      const password = await vscode.window.showInputBox({
        prompt: "Пароль Hub",
        password: true,
        ignoreFocusOut: true,
      });
      if (!password) return;
      try {
        const tok = await loginWithPassword(email.trim(), password);
        setAuthStatus(true, `${email.trim()} · ${tok.role}`);
        startPolling();
        chatProvider.post({
          type: "system",
          text: `Вход OK · ${email.trim()} · ${tok.role} · токены в SecretStorage`,
        });
        chatProvider.post({ type: "auth", text: `Signed in as ${email.trim()}`, error: false });
        vscode.window.showInformationMessage("AI Hub: вход выполнен");
      } catch (err: any) {
        setAuthStatus(false, String(err?.message || err));
        chatProvider.post({ type: "auth", text: String(err?.message || err), error: true });
        vscode.window.showErrorMessage(String(err?.message || err));
      }
    }),

    vscode.commands.registerCommand("aihub.logout", async () => {
      stopPolling();
      await clearTokens();
      setAuthStatus(false);
      chatProvider.post({ type: "system", text: "Вышли из Hub (токены очищены)" });
      chatProvider.post({ type: "auth", text: "Logged out", error: true });
      vscode.window.showInformationMessage("AI Hub: logged out");
    }),

    vscode.commands.registerCommand("aihub.importTokens", async () => {
      chatProvider.reveal();
      const access = await vscode.window.showInputBox({
        prompt: "Access token (от owner /token)",
        ignoreFocusOut: true,
      });
      if (!access) return;
      const refresh = await vscode.window.showInputBox({
        prompt: "Refresh token",
        ignoreFocusOut: true,
      });
      if (!refresh) return;
      try {
        await importTokenPair(access.trim(), refresh.trim());
        setAuthStatus(true);
        startPolling();
        chatProvider.post({ type: "system", text: "Tokens imported into SecretStorage" });
      } catch (err: any) {
        vscode.window.showErrorMessage(String(err?.message || err));
      }
    }),

    vscode.commands.registerCommand("aihub.issueLinkCode", async () => {
      chatProvider.reveal();
      chatProvider.post({ type: "slash", cmd: "linkcode" });
    }),

    vscode.commands.registerCommand("aihub.issueTokens", async () => {
      if (!ensureToken()) return;
      const email = await vscode.window.showInputBox({ prompt: "Email пользователя" });
      if (!email) return;
      try {
        const data = await api("POST", "/api/v1/users/tokens", { email });
        await vscode.env.clipboard.writeText(
          `access=${data.access_token}\nrefresh=${data.refresh_token}`
        );
        chatProvider.reveal();
        chatProvider.post({
          type: "system",
          text: `🎟 Tokens for ${data.email} (${data.role}) copied to clipboard (not shown in panel).`,
        });
        vscode.window.showInformationMessage("Tokens copied to clipboard");
      } catch (err: any) {
        vscode.window.showErrorMessage(String(err?.message || err));
      }
    }),

    vscode.commands.registerCommand("aihub.openChat", () => {
      chatProvider.reveal();
      void vscode.commands.executeCommand("workbench.view.extension.aihub");
    }),

    vscode.commands.registerCommand("aihub.chat", async () => {
      chatProvider.reveal();
      void vscode.commands.executeCommand("workbench.view.extension.aihub");
    }),

    vscode.commands.registerCommand("aihub.newChat", async () => {
      chatProvider.reveal();
      chatProvider.post({ type: "newChat" });
    }),

    vscode.commands.registerCommand("aihub.chats", async () => {
      chatProvider.reveal();
      void vscode.commands.executeCommand("workbench.view.extension.aihub");
      chatProvider.post({ type: "showChats" });
      if (!ensureToken()) return;
      try {
        const list = (await api("GET", "/api/v1/conversations")) as Array<{
          id: string;
          title: string;
        }>;
        chatProvider.post({
          type: "chats",
          chats: list.map((c) => ({
            id: String(c.id),
            title: c.title || String(c.id).slice(0, 8),
          })),
          activeId: getConv() || null,
        });
      } catch (err: any) {
        vscode.window.showErrorMessage(String(err?.message || err));
      }
    }),

    vscode.commands.registerCommand("aihub.prefs", async () => {
      chatProvider.reveal();
      if (!ensureToken()) return;
      try {
        const prefs = await api("GET", "/api/v1/me/prefs");
        const model = await vscode.window.showQuickPick(
          ["auto", "nano", "cheap", "standard", "strong"],
          { placeHolder: `Model (now: ${prefs.preferred_model_tier})` }
        );
        const think = await vscode.window.showQuickPick(
          ["auto", "minimal", "low", "medium", "high"],
          { placeHolder: `Think (now: ${prefs.thinking_level})` }
        );
        const mode = await vscode.window.showQuickPick(
          ["ask", "plan", "agent", "debug", "multitask"],
          { placeHolder: `Mode (now: ${prefs.default_session_mode})` }
        );
        const patch: Record<string, string> = {};
        if (model) patch.preferred_model_tier = model;
        if (think) patch.thinking_level = think;
        if (mode) patch.default_session_mode = mode;
        if (!Object.keys(patch).length) return;
        const updated = await api("PUT", "/api/v1/me/prefs", patch);
        await cfg().update(
          "sessionMode",
          updated.default_session_mode,
          vscode.ConfigurationTarget.Global
        );
        await cfg().update(
          "modelPref",
          updated.preferred_model_tier,
          vscode.ConfigurationTarget.Global
        );
        await cfg().update("thinking", updated.thinking_level, vscode.ConfigurationTarget.Global);
        chatProvider.post({
          type: "prefs",
          mode: updated.default_session_mode,
          model: updated.preferred_model_tier,
          think: updated.thinking_level,
        });
      } catch (err: any) {
        vscode.window.showErrorMessage(String(err?.message || err));
      }
    }),

    vscode.commands.registerCommand("aihub.usage", async () => {
      chatProvider.reveal();
      chatProvider.post({ type: "usage" });
    }),

    vscode.commands.registerCommand("aihub.operator", async () => {
      chatProvider.reveal();
      if (!ensureToken()) return;
      const action = await vscode.window.showQuickPick(["enable", "disable", "status"], {
        placeHolder: "Operator Mode",
      });
      if (!action) return;
      chatProvider.post({ type: "operator", action });
    }),

    vscode.commands.registerCommand("aihub.attachWorkspace", async () => {
      if (!ensureToken()) return;
      const folder = workspaceRoot();
      if (!folder) {
        vscode.window.showErrorMessage("Откройте папку: File → Open Folder");
        return;
      }
      const name = await vscode.window.showInputBox({
        prompt: "Project name",
        value: path.basename(folder) || "local-workspace",
      });
      try {
        startPolling();
        await bridgeHeartbeat();
        await api("POST", "/api/v1/projects", {
          name: name || "local-workspace",
          mode: "local",
          local_alias: folder,
          upload_mode: cfg().get("uploadMode") || "snippets",
        });
        const st = await api("GET", "/api/v1/devices/status");
        const online = st?.online ? "online" : "offline";
        vscode.window.showInformationMessage(`Attached · bridge ${online}: ${folder}`);
        chatProvider.post({
          type: "system",
          text: `Attached: ${folder}\nPC bridge: ${online}`,
        });
      } catch (err: any) {
        vscode.window.showErrorMessage(String(err?.message || err));
      }
    }),

    vscode.commands.registerCommand("aihub.privacyPreview", async () => {
      if (!ensureToken()) return;
      const editor = vscode.window.activeTextEditor;
      if (!editor) return;
      if (pathLooksSensitive(editor.document.fileName)) {
        vscode.window.showWarningMessage("Blocked sensitive path from context.");
        return;
      }
      try {
        const snippet = editor.document.getText().slice(0, 1500);
        const data = await api("POST", "/api/v1/bridge/preview", {
          allow_roots: [workspaceRoot()].filter(Boolean),
          snippets: [{ path: editor.document.fileName, content: snippet }],
        });
        const text =
          `Privacy preview\n` +
          `file: ${editor.document.fileName}\n` +
          `chars sent (snippet): ${snippet.length}\n` +
          `hub total_chars: ${JSON.stringify(data.total_chars)}\n` +
          `Tokens are NOT included.`;
        chatProvider.reveal();
        chatProvider.post({ type: "privacyPreview", text });
        vscode.window.showInformationMessage(`Privacy preview chars: ${JSON.stringify(data.total_chars)}`);
      } catch (err: any) {
        vscode.window.showErrorMessage(String(err?.message || err));
      }
    }),

    vscode.commands.registerCommand("aihub.startBridge", async () => {
      startPolling();
      if (!ensureToken()) return;
      try {
        const st = await api("GET", "/api/v1/devices/status");
        const meta = currentDeviceMeta(context.extensionPath);
        const detail = st.online
          ? `online · ${meta.os}/${meta.shell_kind} · v${(meta as { extension?: string }).extension || extensionVersion()}`
          : `polling · ${meta.os}/${meta.shell_kind}`;
        setBridgeStatus(!!st.online, detail);
        vscode.window.showInformationMessage(`AI Hub PC bridge: ${detail}`);
      } catch (err: any) {
        setBridgeStatus(false, String(err?.message || err));
        vscode.window.showWarningMessage(`Bridge polling on; Hub check failed: ${err?.message || err}`);
      }
    }),

    vscode.commands.registerCommand("aihub.renameChat", async () => {
      chatProvider.reveal();
      chatProvider.post({ type: "rename", title: "" });
    }),

    vscode.commands.registerCommand("aihub.archiveChat", async () => {
      chatProvider.reveal();
      chatProvider.post({ type: "archiveChat" });
    }),

    vscode.commands.registerCommand("aihub.inviteUser", async () => {
      chatProvider.reveal();
      chatProvider.post({ type: "invite", email: "" });
    }),

    vscode.commands.registerCommand("aihub.sendToDevice", async () => {
      if (!ensureToken()) return;
      const text = await vscode.window.showInputBox({
        prompt: "Текст для уведомления на это устройство",
      });
      if (!text) return;
      chatProvider.post({ type: "deliver", text });
    }),

    vscode.commands.registerCommand("aihub.acceptEdit", async (editId?: string) => {
      const id = editId || (await vscode.window.showInputBox({ prompt: "Edit id" }));
      if (!id) return;
      acceptEdit(id);
      pushEdits();
    }),
    vscode.commands.registerCommand("aihub.rejectEdit", async (editId?: string) => {
      const id = editId || (await vscode.window.showInputBox({ prompt: "Edit id" }));
      if (!id) return;
      const r = rejectEdit(id);
      if (!r.ok) vscode.window.showErrorMessage(r.error || "reject failed");
      pushEdits();
    }),
    vscode.commands.registerCommand("aihub.acceptAllEdits", () => {
      acceptAllEdits();
      pushEdits();
      vscode.window.showInformationMessage("AI Hub: all edits accepted");
    }),
    vscode.commands.registerCommand("aihub.rejectAllEdits", () => {
      const r = rejectAllEdits();
      if (!r.ok) vscode.window.showErrorMessage(r.error || "reject all failed");
      else vscode.window.showInformationMessage(`AI Hub: rolled back ${r.rejected} file(s)`);
      pushEdits();
    }),
    vscode.commands.registerCommand("aihub.clearEditReview", () => {
      clearEdits();
      pushEdits();
    })
  );
}

export function deactivate() {
  stopPolling();
}
