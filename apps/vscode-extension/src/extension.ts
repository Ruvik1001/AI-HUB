import * as vscode from "vscode";
import * as fs from "fs";
import * as path from "path";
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
import { localApplyPatch } from "./applyPatch";
import { isBridgeBusy, markBridgeBusy, setBridgeBusyListener } from "./bridgeBusy";
import { ChatViewProvider } from "./chatPanel";
import {
  acceptAllEdits,
  acceptEdit,
  checkpointBeforeWrite,
  clearEdits,
  listPendingEdits,
  publicEdit,
  recordEdit,
  rejectAllEdits,
  rejectEdit,
} from "./editReview";
import { localGlob, localGrep, localTree } from "./localSearch";
import { pathLooksSensitive, resolveInWorkspace } from "./paths";
import { deviceMeta, runShellCommand, type ShellPref } from "./shell";

const CONV_KEY = "aihub.conversationId";
const EXT_VERSION = "0.4.8";
const POLL_IDLE_MS = 1200;
const POLL_BUSY_MS = 400;
const POLL_DRAIN_N = 5;

function workspaceRoot(): string | undefined {
  return vscode.workspace.workspaceFolders?.[0]?.uri.fsPath;
}

function shellPref(): ShellPref {
  return (cfg().get<string>("shell") as ShellPref) || "auto";
}

function resolveSafe(p: string): string {
  const root = workspaceRoot();
  if (!root) throw new Error("No workspace folder");
  return resolveInWorkspace(p, root);
}

function currentDeviceMeta() {
  return deviceMeta(workspaceRoot(), shellPref(), EXT_VERSION);
}

function pushPendingEdits() {
  if (!chatProviderRef) return;
  const edits = listPendingEdits().map(publicEdit);
  chatProviderRef.post({ type: "pendingEdits", edits });
}

async function runLocalTool(tool: string, args: Record<string, unknown>): Promise<Record<string, unknown>> {
  const root = workspaceRoot() || "";
  const meta = currentDeviceMeta();
  try {
    if (tool === "local_list") {
      const dir = resolveSafe(String(args.path || "."));
      const entries = fs.readdirSync(dir, { withFileTypes: true }).slice(0, 200);
      return {
        ok: true,
        path: dir,
        os: meta.os,
        entries: entries.map((e) => ({ name: e.name, dir: e.isDirectory() })),
      };
    }
    if (tool === "local_read") {
      const filePath = resolveSafe(String(args.path || ""));
      const maxChars = Number(args.max_chars || 12000);
      const text = fs.readFileSync(filePath, "utf8");
      return {
        ok: true,
        path: filePath,
        os: meta.os,
        text: text.slice(0, maxChars) + (text.length > maxChars ? "…[truncated]" : ""),
        chars: text.length,
      };
    }
    if (tool === "local_grep") {
      return { ...localGrep(root, args), os: meta.os };
    }
    if (tool === "local_glob") {
      return { ...localGlob(root, args), os: meta.os };
    }
    if (tool === "local_tree") {
      return { ...localTree(root, args), os: meta.os };
    }
    if (tool === "local_write") {
      const filePath = resolveSafe(String(args.path || ""));
      const content = String(args.content ?? "");
      const cp = checkpointBeforeWrite(filePath, root);
      fs.mkdirSync(path.dirname(filePath), { recursive: true });
      fs.writeFileSync(filePath, content, "utf8");
      const edit = recordEdit({
        absPath: filePath,
        root,
        before: cp.before,
        after: content,
        created: cp.created,
      });
      pushPendingEdits();
      return {
        ok: true,
        path: filePath,
        os: meta.os,
        bytes: Buffer.byteLength(content, "utf8"),
        edit_id: edit.id,
        reviewable: true,
      };
    }
    if (tool === "local_apply_patch") {
      const filePath = resolveSafe(String(args.path || ""));
      const cp = checkpointBeforeWrite(filePath, root);
      const result = localApplyPatch(root, args);
      if (!result.ok) return { ...result, os: meta.os };
      const after = result.after ?? fs.readFileSync(filePath, "utf8");
      const edit = recordEdit({
        absPath: filePath,
        root,
        before: cp.before,
        after,
        created: cp.created || !!result.created,
      });
      pushPendingEdits();
      return {
        ok: true,
        path: result.path || filePath,
        os: meta.os,
        bytes: result.bytes,
        edit_id: edit.id,
        reviewable: true,
      };
    }
    if (tool === "local_run") {
      const command = String(args.command || "").trim();
      if (!command) return { ok: false, error: "empty command", os: meta.os };
      const timeout = Math.min(Number(args.timeout_sec || 60), 180) * 1000;
      const out = await runShellCommand(command, {
        cwd: root,
        timeoutMs: timeout,
        shellPref: shellPref(),
      });
      return {
        ok: !out.exit_hint || out.exit_hint === "0",
        command,
        cwd: root,
        os: meta.os,
        shell: out.shell,
        shell_kind: out.kind,
        stdout: String(out.stdout).slice(-12000),
        stderr: String(out.stderr).slice(-4000),
        exit: out.exit_hint || "0",
      };
    }
    return { ok: false, error: `unknown tool ${tool}`, os: meta.os };
  } catch (err: any) {
    return { ok: false, error: String(err?.message || err), os: meta.os };
  }
}

let pollTimer: NodeJS.Timeout | undefined;
let polling = false;
let output: vscode.OutputChannel | undefined;
let chatProviderRef: ChatViewProvider | undefined;

function log(line: string) {
  if (!output) output = vscode.window.createOutputChannel("AI Hub");
  output.appendLine(line);
}

async function processOneJob(job: {
  id: string;
  tool?: string;
  args?: Record<string, unknown>;
}): Promise<boolean> {
  const toolName = String(job.tool || "?");
  const argsPreview = JSON.stringify(job.args || {}).slice(0, 180);
  if (chatProviderRef) {
    chatProviderRef.post({
      type: "trace",
      kind: "tool",
      text: `⚙️ ${toolName} ${argsPreview}`,
    });
  }
  let result: Record<string, unknown>;
  if (job.tool === "device_deliver") {
    const args = (job.args || {}) as Record<string, unknown>;
    const title = String(args.title || "AI Hub");
    const text = String(args.text || "");
    const dest = args.path ? String(args.path) : "";
    if (dest) {
      result = await runLocalTool("local_write", { path: dest, content: text });
    } else {
      result = { ok: true, delivered: true };
    }
    void vscode.window.showInformationMessage(
      `${title}: ${text.slice(0, 180)}${text.length > 180 ? "…" : ""}`
    );
    if (chatProviderRef) {
      chatProviderRef.post({
        type: "system",
        text: `📥 На устройство: ${title}\n${text.slice(0, 4000)}`,
      });
    }
  } else {
    result = await runLocalTool(String(job.tool || ""), job.args || {});
  }
  if (chatProviderRef) {
    const ok = !!result.ok;
    const detail = ok
      ? JSON.stringify(result).slice(0, 400)
      : String(result.error || JSON.stringify(result)).slice(0, 400);
    chatProviderRef.post({
      type: "trace",
      kind: "tool",
      text: `${ok ? "✅" : "❌"} ${toolName} → ${detail}`,
    });
  }
  await api("POST", `/api/v1/devices/jobs/${job.id}/result`, {
    ok: !!result.ok,
    result,
  });
  return true;
}

async function pollOnce() {
  if (polling || !token()) return;
  polling = true;
  let gotJob = false;
  try {
    for (let n = 0; n < POLL_DRAIN_N; n++) {
      const data = await api("POST", "/api/v1/devices/jobs/poll", {
        device: currentDeviceMeta(),
      });
      const job = data?.job;
      if (!job?.id) break;
      gotJob = true;
      markBridgeBusy();
      await processOneJob(job);
    }
  } catch {
    // Hub offline / auth — quiet
  } finally {
    polling = false;
    if (!gotJob && !isBridgeBusy()) {
      restartPollInterval();
    }
  }
}

function restartPollInterval() {
  if (!cfg().get<boolean>("pollJobs", true)) return;
  if (pollTimer) clearInterval(pollTimer);
  const ms = isBridgeBusy() ? POLL_BUSY_MS : POLL_IDLE_MS;
  pollTimer = setInterval(() => {
    void pollOnce();
  }, ms);
}

function startPolling() {
  stopPolling();
  if (!cfg().get<boolean>("pollJobs", true)) return;
  restartPollInterval();
  void pollOnce();
}

function stopPolling() {
  if (pollTimer) clearInterval(pollTimer);
  pollTimer = undefined;
}

export function activate(context: vscode.ExtensionContext) {
  initAuth(context);
  context.subscriptions.push({ dispose: stopPolling });
  output = vscode.window.createOutputChannel("AI Hub");
  context.subscriptions.push(output);
  setBridgeBusyListener(() => restartPollInterval());

  const getConv = () => context.workspaceState.get<string>(CONV_KEY);
  const setConv = (id: string | undefined) => context.workspaceState.update(CONV_KEY, id);

  const chatProvider = new ChatViewProvider(context, { getConv, setConv });
  chatProviderRef = chatProvider;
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
    startPolling();
    chatProvider.post({ type: "noop" });
  })();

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
        startPolling();
        chatProvider.post({
          type: "system",
          text: `Вход OK · ${email.trim()} · ${tok.role} · токены в SecretStorage, access сам обновляется`,
        });
        vscode.window.showInformationMessage("AI Hub: вход выполнен, refresh сохранён");
      } catch (err: any) {
        vscode.window.showErrorMessage(String(err?.message || err));
      }
    }),

    vscode.commands.registerCommand("aihub.logout", async () => {
      stopPolling();
      await clearTokens();
      chatProvider.post({ type: "system", text: "Вышли из Hub (токены очищены)" });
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
        await importTokenPair(access, refresh);
        startPolling();
        chatProvider.post({ type: "system", text: "Токены импортированы · access будет обновляться сам" });
        vscode.window.showInformationMessage("AI Hub: tokens imported");
      } catch (err: any) {
        vscode.window.showErrorMessage(String(err?.message || err));
      }
    }),

    vscode.commands.registerCommand("aihub.issueLinkCode", async () => {
      if (!ensureToken()) return;
      chatProvider.reveal();
      const email = await vscode.window.showInputBox({
        prompt: "Email пользователя (пусто = для себя)",
        placeHolder: "user@example.com",
        ignoreFocusOut: true,
      });
      try {
        const data = await api("POST", "/api/v1/users/link-code", { email: email?.trim() || null });
        chatProvider.post({
          type: "system",
          text: `🔗 ${data.email}: ${data.link_code} (~${data.expires_hint}) → ${data.usage}`,
        });
      } catch (err: any) {
        vscode.window.showErrorMessage(String(err?.message || err));
      }
    }),

    vscode.commands.registerCommand("aihub.issueTokens", async () => {
      if (!ensureToken()) return;
      chatProvider.reveal();
      const email = await vscode.window.showInputBox({
        prompt: "Email пользователя для выдачи JWT",
        placeHolder: "user@example.com",
        ignoreFocusOut: true,
      });
      if (!email?.trim()) return;
      try {
        const data = await api("POST", "/api/v1/users/tokens", { email: email.trim() });
        chatProvider.post({
          type: "system",
          text:
            `🎟 ${data.email} (${data.role})\naccess:\n${data.access_token}\nrefresh:\n${data.refresh_token}`,
        });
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
      chatProvider.post({ type: "noop" });
      if (!ensureToken()) return;
      try {
        const mode = cfg().get<string>("sessionMode") || "ask";
        const title =
          (await vscode.window.showInputBox({
            prompt: "Название чата (как в Telegram)",
            value: "Новый чат",
          })) || "Новый чат";
        const c = await api("POST", "/api/v1/conversations", {
          title,
          session_mode: mode,
          channel: "vscode",
        });
        await setConv(String(c.id));
        chatProvider.post({
          type: "conversation",
          id: String(c.id),
          title: c.title || title,
          messages: [],
        });
        vscode.window.showInformationMessage(`New chat: ${c.title || c.id}`);
      } catch (err: any) {
        vscode.window.showErrorMessage(String(err?.message || err));
      }
    }),

    vscode.commands.registerCommand("aihub.chats", async () => {
      chatProvider.reveal();
      void vscode.commands.executeCommand("workbench.view.extension.aihub");
      chatProvider.post({ type: "showChats" });
      if (!ensureToken()) return;
      try {
        const list = (await api("GET", "/api/v1/conversations")) as Array<{ id: string; title: string }>;
        chatProvider.post({
          type: "chats",
          chats: list.map((c) => ({ id: String(c.id), title: c.title || String(c.id).slice(0, 8) })),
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
        await cfg().update("sessionMode", updated.default_session_mode, vscode.ConfigurationTarget.Global);
        await cfg().update("modelPref", updated.preferred_model_tier, vscode.ConfigurationTarget.Global);
        await cfg().update("thinking", updated.thinking_level, vscode.ConfigurationTarget.Global);
        chatProvider.post({
          type: "prefs",
          mode: updated.default_session_mode,
          model: updated.preferred_model_tier,
          think: updated.thinking_level,
        });
        vscode.window.showInformationMessage(
          `Prefs: model=${updated.preferred_model_tier} think=${updated.thinking_level} mode=${updated.default_session_mode}`
        );
      } catch (err: any) {
        vscode.window.showErrorMessage(String(err?.message || err));
      }
    }),

    vscode.commands.registerCommand("aihub.usage", async () => {
      chatProvider.reveal();
      if (!ensureToken()) return;
      try {
        const u = await api("GET", "/api/v1/usage/summary");
        const msg =
          `Day $${Number(u.daily_spend).toFixed(4)} / ${u.limits?.daily_usd}\n` +
          `Month $${Number(u.monthly_spend).toFixed(4)} / ${u.limits?.monthly_usd}\n` +
          `Hub $${Number(u.hub_monthly_spend).toFixed(4)} / ${u.limits?.hub_monthly_usd}`;
        log(`\n—— usage ——\n${msg}\n`);
        chatProvider.post({ type: "system", text: `Usage: ${msg.replace(/\n/g, " · ")}` });
      } catch (err: any) {
        vscode.window.showErrorMessage(String(err?.message || err));
      }
    }),

    vscode.commands.registerCommand("aihub.operator", async () => {
      chatProvider.reveal();
      if (!ensureToken()) return;
      const action = await vscode.window.showQuickPick(["enable", "disable", "status"], {
        placeHolder: "Operator Mode",
      });
      if (!action) return;
      try {
        if (action === "status") {
          const me = await api("GET", "/api/v1/me");
          const st = await api("GET", "/api/v1/devices/status");
          const osLabel = st.device?.os ? ` · OS=${st.device.os}` : "";
          const text = `Operator=${me.operator_mode_enabled ? "ON" : "OFF"} · PC bridge=${st.online ? "online" : "offline"}${osLabel}`;
          chatProvider.post({ type: "system", text });
          return;
        }
        if (action === "disable") {
          await api("POST", "/api/v1/operator/disable");
          chatProvider.post({ type: "system", text: "Operator Mode OFF" });
          return;
        }
        const password = await vscode.window.showInputBox({
          prompt: "Hub login password (not SSH)",
          password: true,
        });
        if (!password) return;
        await api("POST", "/api/v1/operator/enable", { password, ttl_minutes: 60 });
        chatProvider.post({ type: "system", text: "Operator Mode ON (60m)" });
      } catch (err: any) {
        vscode.window.showErrorMessage(String(err?.message || err));
      }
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
        // Heartbeat once so Hub sees workspace path before next chat
        await api("POST", "/api/v1/devices/jobs/poll", { device: currentDeviceMeta() });
        await api("POST", "/api/v1/projects", {
          name: name || "local-workspace",
          mode: "local",
          local_alias: folder,
          upload_mode: cfg().get("uploadMode") || "snippets",
        });
        const st = await api("GET", "/api/v1/devices/status");
        const online = st?.online ? "online" : "offline";
        const msg =
          `Attached: ${folder}\nPC bridge: ${online}\n` +
          `Дальше: Mode=Agent (или Ask), спроси «что в репе» — агент вызовет local_list.`;
        vscode.window.showInformationMessage(`Attached · bridge ${online}: ${folder}`);
        chatProvider.post({ type: "system", text: msg });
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
        const data = await api("POST", "/api/v1/bridge/preview", {
          allow_roots: [workspaceRoot()].filter(Boolean),
          snippets: [{ path: editor.document.fileName, content: editor.document.getText().slice(0, 1500) }],
        });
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
        const meta = currentDeviceMeta();
        const detail = st.online
          ? `online · ${meta.os}/${meta.shell_kind}`
          : `polling · ${meta.os}/${meta.shell_kind} (Hub sees you after ~3s)`;
        vscode.window.showInformationMessage(`AI Hub PC bridge: ${detail}`);
      } catch (err: any) {
        vscode.window.showWarningMessage(`Bridge polling on; Hub check failed: ${err?.message || err}`);
      }
    }),

    vscode.commands.registerCommand("aihub.renameChat", async () => {
      chatProvider.reveal();
      chatProvider.post({ type: "rename", title: "" });
    }),

    vscode.commands.registerCommand("aihub.inviteUser", async () => {
      if (!ensureToken()) return;
      const email = await vscode.window.showInputBox({ prompt: "Email нового пользователя" });
      if (!email) return;
      const password = await vscode.window.showInputBox({
        prompt: "Пароль (пусто = сгенерировать)",
        password: true,
      });
      try {
        const data = await api("POST", "/api/v1/users/invite", {
          email,
          password: password || null,
          role: "member",
          with_link: true,
        });
        chatProvider.reveal();
        const link = data.link_code ? ` · /link ${data.link_code}` : "";
        chatProvider.post({
          type: "system",
          text: `✅ ${data.email} · pass ${data.password} · role ${data.role}${link}`,
        });
        vscode.window.showInformationMessage(`Invited ${data.email}`);
      } catch (err: any) {
        vscode.window.showErrorMessage(String(err?.message || err));
      }
    }),

    vscode.commands.registerCommand("aihub.sendToDevice", async () => {
      if (!ensureToken()) return;
      const text = await vscode.window.showInputBox({ prompt: "Текст для уведомления на это устройство" });
      if (!text) return;
      chatProvider.post({ type: "deliver", text });
    }),

    vscode.commands.registerCommand("aihub.acceptEdit", async (editId?: string) => {
      const id = editId || (await vscode.window.showInputBox({ prompt: "Edit id" }));
      if (!id) return;
      acceptEdit(id);
      pushPendingEdits();
    }),
    vscode.commands.registerCommand("aihub.rejectEdit", async (editId?: string) => {
      const id = editId || (await vscode.window.showInputBox({ prompt: "Edit id" }));
      if (!id) return;
      const r = rejectEdit(id);
      if (!r.ok) vscode.window.showErrorMessage(r.error || "reject failed");
      pushPendingEdits();
    }),
    vscode.commands.registerCommand("aihub.acceptAllEdits", () => {
      acceptAllEdits();
      pushPendingEdits();
      vscode.window.showInformationMessage("AI Hub: all edits accepted");
    }),
    vscode.commands.registerCommand("aihub.rejectAllEdits", () => {
      const r = rejectAllEdits();
      if (!r.ok) vscode.window.showErrorMessage(r.error || "reject all failed");
      else vscode.window.showInformationMessage(`AI Hub: rolled back ${r.rejected} file(s)`);
      pushPendingEdits();
    }),
    vscode.commands.registerCommand("aihub.clearEditReview", () => {
      clearEdits();
      pushPendingEdits();
    })
  );
}


export function deactivate() {
  stopPolling();
}
