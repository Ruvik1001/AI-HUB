import * as vscode from "vscode";
import { api, cfg, ensureToken, loadStoredAuth, token } from "./api";
import { markBridgeBusy } from "./bridgeBusy";
import {
  acceptAllEdits,
  acceptEdit,
  listPendingEdits,
  publicEdit,
  rejectAllEdits,
  rejectEdit,
  rejectHunksInWorkspace,
} from "./editReview";
import { pathLooksSensitive } from "./paths";

function workspaceRoot(): string | undefined {
  return vscode.workspace.workspaceFolders?.[0]?.uri.fsPath;
}

const CONV_KEY = "aihub.conversationId";

export type ChatHost = {
  getConv: () => string | undefined;
  setConv: (id: string | undefined) => Thenable<void>;
};

export class ChatViewProvider implements vscode.WebviewViewProvider {
  public static readonly viewType = "aihub.chatView";

  private view?: vscode.WebviewView;
  private busy = false;
  private chatAbort?: AbortController;

  constructor(
    private readonly context: vscode.ExtensionContext,
    private readonly host: ChatHost
  ) {}

  resolveWebviewView(
    webviewView: vscode.WebviewView,
    _context: vscode.WebviewViewResolveContext,
    _token: vscode.CancellationToken
  ): void {
    this.view = webviewView;
    webviewView.webview.options = {
      enableScripts: true,
      localResourceRoots: [this.context.extensionUri],
    };
    webviewView.webview.html = this.html(webviewView.webview);
    webviewView.webview.onDidReceiveMessage((msg) => {
      void this.onMessage(msg);
    });
    void this.bootstrap();
  }

  reveal() {
    void vscode.commands.executeCommand("aihub.chatView.focus");
  }

  post(payload: Record<string, unknown>) {
    void this.view?.webview.postMessage(payload);
  }

  private async bootstrap() {
    await loadStoredAuth();
    if (!token()) {
      this.post({
        type: "status",
        text: "Нет сессии: Command Palette → «AI Hub: Login» (apiUrl в Settings).",
        error: true,
      });
      return;
    }
    try {
      const me = await api("GET", "/api/v1/me").catch(() => null);
      const prefs = await api("GET", "/api/v1/me/prefs").catch(() => null);
      const mode = prefs?.default_session_mode || me?.default_session_mode || cfg().get("sessionMode") || "ask";
      const model = prefs?.preferred_model_tier || me?.preferred_model_tier || cfg().get("modelPref") || "auto";
      const think = prefs?.thinking_level || me?.thinking_level || cfg().get("thinking") || "auto";
      this.post({
        type: "prefs",
        mode,
        model,
        think,
        role: me?.role || "",
        email: me?.email || "",
      });
      await this.refreshChats();
      // Sticky chat is shared with Telegram/Web — prefer Hub over local cache
      const sticky = me?.active_conversation_id ? String(me.active_conversation_id) : "";
      const cid = sticky || this.host.getConv();
      if (cid) {
        await this.loadConversation(cid);
      } else {
        this.post({ type: "ready", conversationId: null, title: "Новый чат" });
      }
    } catch (err: any) {
      this.post({ type: "status", text: String(err?.message || err), error: true });
    }
  }

  private async refreshChats() {
    const list = (await api("GET", "/api/v1/conversations")) as Array<{
      id: string;
      title: string;
      session_mode?: string;
      active?: boolean;
    }>;
    const sticky = list.find((c) => c.active);
    const activeId = sticky ? String(sticky.id) : this.host.getConv() || null;
    if (activeId) await this.host.setConv(activeId);
    this.post({
      type: "chats",
      chats: list.map((c) => ({
        id: String(c.id),
        title: `${c.active ? "★ " : ""}${c.title || String(c.id).slice(0, 8)}`,
        mode: c.session_mode || "",
        active: !!c.active,
      })),
      activeId,
    });
  }

  private async loadConversation(id: string) {
    await this.host.setConv(id);
    try {
      await api("POST", `/api/v1/conversations/${id}/activate`);
    } catch {
      /* older API */
    }
    let messages: Array<{ role: string; content: string; channel?: string }> = [];
    try {
      const rows = (await api(
        "GET",
        `/api/v1/conversations/${id}/messages?limit=500`
      )) as Array<{ role: string; content: string; channel?: string }>;
      messages = rows.map((m) => ({
        role: m.role,
        content: m.content || "",
        channel: m.channel || "",
      }));
    } catch {
      // older API without messages endpoint — empty until next send
    }
    let title = id.slice(0, 8);
    try {
      const list = (await api("GET", "/api/v1/conversations")) as Array<{ id: string; title: string }>;
      title = list.find((c) => String(c.id) === id)?.title || title;
    } catch {
      /* ignore */
    }
    this.post({ type: "conversation", id, title, messages });
    await this.refreshChats();
  }

  private async onMessage(msg: any) {
    const type = String(msg?.type || "");
    if (type === "ready") {
      await this.bootstrap();
      return;
    }
    if (type === "refresh") {
      await this.bootstrap();
      return;
    }
    if (type === "selectChat") {
      if (!ensureToken()) return;
      await this.loadConversation(String(msg.id));
      return;
    }
    if (type === "newChat") {
      await this.newChat(typeof msg.title === "string" ? msg.title : undefined);
      return;
    }
    if (type === "rename") {
      await this.renameChat(String(msg.title || ""));
      return;
    }
    if (type === "invite") {
      await this.inviteUser(String(msg.email || ""), msg.password ? String(msg.password) : undefined);
      return;
    }
    if (type === "deliver") {
      await this.deliverToDevice(String(msg.text || ""));
      return;
    }
    if (type === "deleteChat") {
      await this.deleteChat();
      return;
    }
    if (type === "abort") {
      await this.abortChat();
      return;
    }
    if (type === "context") {
      await this.showContext();
      return;
    }
    if (type === "setPrefs") {
      await this.applyPrefs(msg);
      return;
    }
    if (type === "send") {
      await this.send(String(msg.text || ""));
      return;
    }
    if (type === "slash") {
      await this.handleSlash(String(msg.cmd || ""), String(msg.arg || ""));
      return;
    }
    if (type === "usage") {
      await this.showUsage();
      return;
    }
    if (type === "operator") {
      await this.operator(String(msg.action || "status"));
      return;
    }
    if (type === "acceptEdit") {
      acceptEdit(String(msg.id || ""));
      this.postPendingEdits();
      return;
    }
    if (type === "rejectEdit") {
      const r = rejectEdit(String(msg.id || ""));
      if (!r.ok) this.post({ type: "system", text: `Rollback failed: ${r.error}` });
      else this.post({ type: "system", text: "↩️ Файл откатан" });
      this.postPendingEdits();
      return;
    }
    if (type === "acceptAllEdits") {
      acceptAllEdits();
      this.post({ type: "system", text: "✅ Все правки приняты" });
      this.postPendingEdits();
      return;
    }
    if (type === "rejectAllEdits") {
      const r = rejectAllEdits();
      if (!r.ok) this.post({ type: "system", text: `Rollback failed: ${r.error}` });
      else this.post({ type: "system", text: `↩️ Откат ${r.rejected} файл(ов)` });
      this.postPendingEdits();
      return;
    }
    if (type === "rejectHunks") {
      const root = workspaceRoot();
      if (!root) return;
      const indices = Array.isArray(msg.hunks) ? msg.hunks.map((n: any) => Number(n)) : [];
      const r = rejectHunksInWorkspace(String(msg.id || ""), indices, root);
      if (!r.ok) this.post({ type: "system", text: `Hunk reject failed: ${r.error}` });
      this.postPendingEdits();
      return;
    }
    if (type === "switchMode") {
      const mode = String(msg.mode || "");
      if (!["ask", "plan", "agent", "debug", "multitask"].includes(mode)) return;
      await cfg().update("sessionMode", mode, vscode.ConfigurationTarget.Global);
      try {
        await api("PATCH", "/api/v1/me/prefs", { default_session_mode: mode });
      } catch {
        /* older API */
      }
      this.post({ type: "prefs", mode });
      this.post({ type: "system", text: `Mode → ${mode}` });
      const resend = String(msg.resend || "").trim();
      if (resend) await this.send(resend);
      return;
    }
  }

  private postPendingEdits() {
    this.post({ type: "pendingEdits", edits: listPendingEdits().map(publicEdit) });
  }

  private async newChat(titleHint?: string) {
    if (!ensureToken()) return;
    try {
      const title =
        titleHint ||
        (await vscode.window.showInputBox({
          prompt: "Название чата (общее с Telegram/Web)",
          value: "Новый чат",
        })) ||
        "Новый чат";
      const mode = cfg().get<string>("sessionMode") || "ask";
      const c = await api("POST", "/api/v1/conversations", {
        title: title.trim().slice(0, 120),
        session_mode: mode,
        channel: "vscode",
      });
      await this.host.setConv(String(c.id));
      this.post({
        type: "conversation",
        id: String(c.id),
        title: c.title || title,
        messages: [],
      });
      await this.refreshChats();
      this.post({ type: "status", text: `Новый чат: ${c.title || c.id}` });
    } catch (err: any) {
      this.post({ type: "status", text: String(err?.message || err), error: true });
    }
  }

  private async renameChat(title: string) {
    if (!ensureToken()) return;
    const id = this.host.getConv();
    if (!id) {
      this.post({ type: "status", text: "Нет активного чата", error: true });
      return;
    }
    const name =
      title.trim() ||
      (await vscode.window.showInputBox({ prompt: "Новое название чата" })) ||
      "";
    if (!name.trim()) return;
    try {
      const c = await api("PATCH", `/api/v1/conversations/${id}`, { title: name.trim() });
      this.post({ type: "status", text: `Переименовано: ${c.title}` });
      await this.refreshChats();
      this.post({ type: "conversationTitle", title: c.title });
    } catch (err: any) {
      this.post({ type: "status", text: String(err?.message || err), error: true });
    }
  }

  private async inviteUser(email: string, password?: string) {
    if (!ensureToken()) return;
    try {
      const data = await api("POST", "/api/v1/users/invite", {
        email,
        password: password || null,
        role: "member",
        with_link: true,
      });
      const link = data.link_code ? `\nlink: /link ${data.link_code} (~${data.link_expires_hint || "15m"})` : "";
      this.post({
        type: "system",
        text:
          `✅ Пользователь создан\nemail: ${data.email}\npassword: ${data.password}\nrole: ${data.role}${link}\n` +
          `Пароль → Login; код → Telegram /link.`,
      });
    } catch (err: any) {
      this.post({ type: "status", text: String(err?.message || err), error: true });
    }
  }

  private async issueLinkCode(email?: string) {
    if (!ensureToken()) return;
    try {
      const data = await api("POST", "/api/v1/users/link-code", { email: email || null });
      this.post({
        type: "system",
        text:
          `🔗 Link-код для ${data.email}\n` +
          `code: ${data.link_code} (~${data.expires_hint})\n` +
          `В боте: ${data.usage}`,
      });
    } catch (err: any) {
      this.post({ type: "status", text: String(err?.message || err), error: true });
    }
  }

  private async issueTokens(email: string) {
    if (!ensureToken()) return;
    try {
      const data = await api("POST", "/api/v1/users/tokens", { email });
      this.post({
        type: "system",
        text:
          `🎟 Токены для ${data.email} (${data.role})\n` +
          `access:\n${data.access_token}\n` +
          `refresh:\n${data.refresh_token}\n` +
          `Import: Command «AI Hub: Import Tokens»`,
      });
    } catch (err: any) {
      this.post({ type: "status", text: String(err?.message || err), error: true });
    }
  }

  private async deleteChat() {
    if (!ensureToken()) return;
    const id = this.host.getConv();
    if (!id) {
      this.post({ type: "status", text: "Нет активного чата", error: true });
      return;
    }
    const ok = await vscode.window.showWarningMessage(
      "Удалить активный чат? История и summary этого чата пропадут.",
      { modal: true },
      "Удалить"
    );
    if (ok !== "Удалить") return;
    try {
      const data = await api("DELETE", `/api/v1/conversations/${id}`);
      await this.host.setConv(undefined);
      this.post({ type: "system", text: `🗑 Удалён: ${data.title || id}` });
      await this.refreshChats();
      const list = (await api("GET", "/api/v1/conversations")) as Array<{
        id: string;
        active?: boolean;
      }>;
      const next = list.find((c) => c.active) || list[0];
      if (next) await this.loadConversation(String(next.id));
      else this.post({ type: "ready", conversationId: null, title: "Нет чатов" });
    } catch (err: any) {
      this.post({ type: "status", text: String(err?.message || err), error: true });
    }
  }

  private async showContext() {
    if (!ensureToken()) return;
    const id = this.host.getConv();
    if (!id) {
      this.post({ type: "status", text: "Нет активного чата", error: true });
      return;
    }
    try {
      const data = await api("GET", `/api/v1/conversations/${id}/context`);
      const preview = (data.uncompressed_preview || []).slice(-10).join("\n");
      const summary = (data.summary || "(пусто)").slice(0, 1200);
      this.post({
        type: "system",
        text:
          `Контекст «${data.title}»\n` +
          `Заполненность: ${data.fill_pct}% (hot ${data.hot_count}/${data.hot_window}, ` +
          `compact≈${data.compact_trigger}${data.will_compact_soon ? ", скоро сжатие" : ""})\n` +
          `Summary chars: ${data.summary_chars}\n\n` +
          `Uncompressed:\n${preview || "(пусто)"}\n\n` +
          `Summary:\n${summary}`,
      });
    } catch (err: any) {
      this.post({ type: "status", text: String(err?.message || err), error: true });
    }
  }

  private async deliverToDevice(text: string) {
    if (!ensureToken()) return;
    try {
      const data = await api("POST", "/api/v1/devices/deliver", {
        title: "AI Hub",
        text,
      });
      if (data?.ok === false || data?.device_online === false) {
        this.post({
          type: "status",
          text: String(data?.error || "Bridge offline"),
          error: true,
        });
        return;
      }
      this.post({ type: "system", text: "✅ Отправлено на это устройство (notification)" });
    } catch (err: any) {
      this.post({ type: "status", text: String(err?.message || err), error: true });
    }
  }

  private async applyPrefs(msg: any) {
    const mode = msg.mode as string | undefined;
    const model = msg.model as string | undefined;
    const think = msg.think as string | undefined;
    if (mode) await cfg().update("sessionMode", mode, vscode.ConfigurationTarget.Global);
    if (model) await cfg().update("modelPref", model, vscode.ConfigurationTarget.Global);
    if (think) await cfg().update("thinking", think, vscode.ConfigurationTarget.Global);
    try {
      if (ensureToken()) {
        const patch: Record<string, string> = {};
        if (mode) patch.default_session_mode = mode;
        if (model) patch.preferred_model_tier = model;
        if (think) patch.thinking_level = think;
        if (Object.keys(patch).length) {
          await api("PUT", "/api/v1/me/prefs", patch);
        }
      }
    } catch {
      /* local prefs still applied */
    }
    this.post({
      type: "prefs",
      mode: cfg().get("sessionMode"),
      model: cfg().get("modelPref"),
      think: cfg().get("thinking"),
    });
  }

  private async showUsage() {
    if (!ensureToken()) return;
    try {
      const u = await api("GET", "/api/v1/usage/summary");
      const text =
        `Day $${Number(u.daily_spend).toFixed(4)} / ${u.limits?.daily_usd} · ` +
        `Month $${Number(u.monthly_spend).toFixed(4)} / ${u.limits?.monthly_usd} · ` +
        `Hub $${Number(u.hub_monthly_spend).toFixed(4)} / ${u.limits?.hub_monthly_usd}`;
      this.post({ type: "system", text: `Usage: ${text}` });
    } catch (err: any) {
      this.post({ type: "status", text: String(err?.message || err), error: true });
    }
  }

  private async operator(action: string) {
    if (!ensureToken()) return;
    try {
      if (action === "status") {
        const me = await api("GET", "/api/v1/me");
        const st = await api("GET", "/api/v1/devices/status");
        this.post({
          type: "system",
          text: `Operator=${me.operator_mode_enabled ? "ON" : "OFF"} · bridge=${st.online ? "online" : "offline"}`,
        });
        return;
      }
      if (action === "disable") {
        await api("POST", "/api/v1/operator/disable");
        this.post({ type: "system", text: "Operator Mode OFF" });
        return;
      }
      const password = await vscode.window.showInputBox({
        prompt: "Hub login password (not SSH)",
        password: true,
      });
      if (!password) return;
      await api("POST", "/api/v1/operator/enable", { password, ttl_minutes: 60 });
      this.post({ type: "system", text: "Operator Mode ON (60m)" });
    } catch (err: any) {
      this.post({ type: "status", text: String(err?.message || err), error: true });
    }
  }

  private async handleSlash(cmd: string, arg: string) {
    const c = cmd.toLowerCase().replace(/^\//, "");
    if (c === "help" || c === "?") {
      this.post({ type: "showHelp" });
      this.post({
        type: "system",
        text:
          "Команды:\n" +
          "/chats — список (общий с TG)\n" +
          "/new [название] — новый чат\n" +
          "/rename имя — переименовать\n" +
          "/send текст — на это устройство\n" +
          "/invite email [password] — новый пользователь (+ link-код)\n" +
          "/linkcode [email] — код /link для пользователя\n" +
          "/token email — выдать access+refresh\n" +
          "/delete — удалить активный чат\n" +
          "/context — заполненность + uncompressed + summary\n" +
          "/users · /user block|unblock|password|delete email …\n" +
          "/usage · /prefs · /operator · /bridge · /help",
      });
      return;
    }
    if (c === "chats" || c === "chat") {
      await this.refreshChats();
      this.post({ type: "showChats" });
      this.post({ type: "system", text: "Список чатов слева — кликните, чтобы переключить (★ sticky общий с TG)." });
      return;
    }
    if (c === "new" || c === "newchat") {
      await this.newChat(arg || undefined);
      return;
    }
    if (c === "rename") {
      await this.renameChat(arg);
      return;
    }
    if (c === "send" || c === "deliver") {
      if (!arg.trim()) {
        this.post({ type: "system", text: "Использование: /send текст для уведомления на ПК" });
        return;
      }
      await this.deliverToDevice(arg);
      return;
    }
    if (c === "invite") {
      const parts = arg.trim().split(/\s+/);
      if (!parts[0]) {
        this.post({ type: "system", text: "Использование: /invite user@email.com [password]" });
        return;
      }
      await this.inviteUser(parts[0], parts[1]);
      return;
    }
    if (c === "linkcode" || c === "link-code" || c === "tgcode") {
      await this.issueLinkCode(arg.trim() || undefined);
      return;
    }
    if (c === "token" || c === "tokens") {
      const email = arg.trim().split(/\s+/)[0];
      if (!email) {
        this.post({ type: "system", text: "Использование: /token user@email.com" });
        return;
      }
      await this.issueTokens(email);
      return;
    }
    if (c === "delete" || c === "del" || c === "rm") {
      await this.deleteChat();
      return;
    }
    if (c === "context" || c === "ctx") {
      await this.showContext();
      return;
    }
    if (c === "users") {
      try {
        const rows = (await api("GET", "/api/v1/users")) as Array<{
          email: string;
          role: string;
          is_active: boolean;
          display_name: string;
        }>;
        this.post({
          type: "system",
          text: rows
            .map((u) => `${u.is_active ? "✅" : "🚫"} ${u.email} · ${u.role} · ${u.display_name}`)
            .join("\n"),
        });
      } catch (err: any) {
        this.post({ type: "status", text: String(err?.message || err), error: true });
      }
      return;
    }
    if (c === "user") {
      const parts = arg.trim().split(/\s+/);
      const act = (parts[0] || "").toLowerCase();
      const email = parts[1] || "";
      if (!email) {
        this.post({
          type: "system",
          text: "/user block|unblock|password|delete email [NEWPASS]",
        });
        return;
      }
      try {
        if (act === "delete" || act === "del") {
          const list = (await api("GET", "/api/v1/users")) as Array<{ id: string; email: string }>;
          const hit = list.find((u) => u.email.toLowerCase() === email.toLowerCase());
          if (!hit) throw new Error("user not found");
          await api("DELETE", `/api/v1/users/${hit.id}`);
          this.post({ type: "system", text: `🗑 Удалён ${email}` });
          return;
        }
        if (act === "block" || act === "unblock" || act === "password" || act === "pass") {
          const list = (await api("GET", "/api/v1/users")) as Array<{ id: string; email: string }>;
          const hit = list.find((u) => u.email.toLowerCase() === email.toLowerCase());
          if (!hit) throw new Error("user not found");
          const patch: Record<string, unknown> = {};
          if (act === "block") patch.is_active = false;
          if (act === "unblock") patch.is_active = true;
          if (act === "password" || act === "pass") {
            if (!parts[2] || parts[2].length < 8) throw new Error("password min 8");
            patch.password = parts[2];
          }
          await api("PATCH", `/api/v1/users/${hit.id}`, patch);
          this.post({ type: "system", text: `OK ${act} ${email}` });
          return;
        }
        this.post({ type: "system", text: "block|unblock|password|delete" });
      } catch (err: any) {
        this.post({ type: "status", text: String(err?.message || err), error: true });
      }
      return;
    }
    if (c === "bridge") {
      void vscode.commands.executeCommand("aihub.startBridge");
      this.post({ type: "system", text: "PC Bridge polling включён." });
      return;
    }
    if (c === "usage") {
      await this.showUsage();
      return;
    }
    if (c === "prefs") {
      this.post({
        type: "system",
        text: `Сейчас: mode=${cfg().get("sessionMode")} model=${cfg().get("modelPref")} think=${cfg().get("thinking")} — меняйте в панели сверху.`,
      });
      return;
    }
    if (c === "operator" || c === "op") {
      const a = (arg || "status").toLowerCase();
      if (a === "on" || a === "enable") await this.operator("enable");
      else if (a === "off" || a === "disable") await this.operator("disable");
      else await this.operator("status");
      return;
    }
    this.post({ type: "system", text: `Неизвестная команда /${c}. /help — список.` });
  }

  private async send(raw: string) {
    const text = raw.trim();
    if (!text || this.busy) return;
    if (!ensureToken()) return;

    if (text.startsWith("/")) {
      const parts = text.slice(1).split(/\s+/);
      const cmd = parts[0] || "";
      const arg = parts.slice(1).join(" ");
      await this.handleSlash(cmd, arg);
      return;
    }

    const editor = vscode.window.activeTextEditor;
    const selection = editor?.document.getText(editor.selection) || "";
    const filePath = editor?.document.fileName || "";
    if (filePath && pathLooksSensitive(filePath)) {
      this.post({ type: "status", text: "Blocked sensitive path from context.", error: true });
      return;
    }

    const mode = cfg().get<string>("sessionMode") || "ask";
    const modelPref = cfg().get<string>("modelPref") || "auto";
    const thinking = cfg().get<string>("thinking") || "auto";
    const message = selection
      ? `${text}\n\n\`\`\`\n${selection.slice(0, 4000)}\n\`\`\``
      : text;

    this.busy = true;
    this.chatAbort?.abort();
    this.chatAbort = new AbortController();
    const signal = this.chatAbort.signal;
    markBridgeBusy();
    this.post({ type: "user", content: text });
    this.post({ type: "status", text: "Думаю…", busy: true });
    this.post({ type: "busy", busy: true });
    try {
      const data = await api(
        "POST",
        "/api/v1/chat",
        {
          conversation_id: this.host.getConv() || null,
          message,
          session_mode: mode,
          channel: "vscode",
          auto_route: true,
          model_tier: modelPref === "auto" ? null : modelPref,
          thinking_level: thinking === "auto" ? null : thinking,
        },
        { signal }
      );
      if (data.conversation_id) await this.host.setConv(String(data.conversation_id));
      let reply = String(data.reply || data.detail || "No reply");
      // Client safety net: never show raw tool markup if API missed a strip
      reply = reply
        .replace(/```(?:tool|function|tool_call)?[\s\S]*?```/gi, "")
        .replace(/(?:DSML\s*)?invoke\s+name=["']\w+["'][\s\S]*?(?=(?:(?:DSML\s*)?invoke\s+name=)|$)/gi, "")
        .replace(/<tool_call>[\s\S]*?<\/tool_call>/gi, "")
        .replace(/\b(?:call|run|tool)\s+[a-z_][\w]*\s*\([^)]*\)/gi, "")
        .replace(/\n{3,}/g, "\n\n")
        .trim();
      if (!reply) {
        reply =
          "Модель попыталась вызвать инструмент, но ответ пришёл как текст. " +
          "Включи Mode=Agent, нажми «AI Hub: Start PC Bridge», повтори.";
      }
      const reasoning = String(data.reasoning || "").trim();
      if (reasoning) {
        this.post({ type: "trace", kind: "reasoning", text: reasoning.slice(0, 8000) });
      }
      const trace = Array.isArray(data.tool_trace) ? data.tool_trace : [];
      for (const step of trace) {
        if (!step || typeof step !== "object") continue;
        const ok = (step as any).ok !== false;
        const tool = String((step as any).tool || "?");
        const args = String((step as any).args || "");
        const result = String((step as any).result || "");
        this.post({
          type: "trace",
          kind: "tool",
          text: `${ok ? "✅" : "❌"} ${tool} ${args}${result ? ` → ${result}` : ""}`.slice(0, 1200),
        });
      }
      const footer = data.usage_footer ? String(data.usage_footer) : "";
      this.post({
        type: "assistant",
        content: reply,
        footer,
        tier: data.tier,
        conversationId: data.conversation_id ? String(data.conversation_id) : null,
      });
      this.postPendingEdits();
      const suggested = String(data.suggested_mode || "").trim();
      if (suggested && suggested !== mode) {
        this.post({
          type: "suggestMode",
          mode: suggested,
          reason: String(data.suggested_mode_reason || ""),
          resend: text,
        });
      }
      await this.refreshChats();
      this.post({ type: "status", text: "", busy: false });
    } catch (err: any) {
      if (signal.aborted || err?.name === "AbortError") {
        this.post({ type: "system", text: "⏹ Прервано" });
        this.post({ type: "status", text: "", busy: false });
      } else {
        this.post({ type: "status", text: String(err?.message || err), error: true, busy: false });
      }
    } finally {
      this.busy = false;
      this.chatAbort = undefined;
      this.post({ type: "busy", busy: false });
    }
  }

  private async abortChat() {
    this.chatAbort?.abort();
    this.post({ type: "status", text: "Прерываю…", busy: true });
    try {
      await api("POST", "/api/v1/hub/abort", { request_id: "mine" });
    } catch {
      /* best-effort */
    }
    this.post({ type: "system", text: "⏹ Запрос на прерывание отправлен" });
  }

  private html(webview: vscode.Webview): string {
    const nonce = String(Date.now()) + Math.random().toString(36).slice(2);
    const csp = [
      `default-src 'none'`,
      `style-src ${webview.cspSource} 'unsafe-inline'`,
      `script-src 'nonce-${nonce}'`,
    ].join("; ");

    return `<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="UTF-8" />
<meta http-equiv="Content-Security-Policy" content="${csp}" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>AI Hub</title>
<style>
  :root {
    --bg: var(--vscode-sideBar-background);
    --fg: var(--vscode-foreground);
    --muted: var(--vscode-descriptionForeground);
    --border: var(--vscode-panel-border, rgba(127,127,127,.35));
    --input: var(--vscode-input-background);
    --inputFg: var(--vscode-input-foreground);
    --btn: var(--vscode-button-background);
    --btnFg: var(--vscode-button-foreground);
    --listHover: var(--vscode-list-hoverBackground);
    --listActive: var(--vscode-list-activeSelectionBackground);
    --listActiveFg: var(--vscode-list-activeSelectionForeground);
    --font: var(--vscode-font-family);
    --fs: var(--vscode-font-size, 13px);
  }
  * { box-sizing: border-box; }
  html, body {
    height: 100%; margin: 0; padding: 0;
    font-family: var(--font); font-size: var(--fs); color: var(--fg); background: var(--bg);
  }
  #app { display: flex; flex-direction: column; height: 100%; min-height: 0; }
  .toolbar {
    display: flex; flex-wrap: wrap; gap: 4px; padding: 8px; border-bottom: 1px solid var(--border);
    align-items: center;
  }
  .toolbar select, .toolbar button {
    font: inherit; font-size: 11px; max-width: 100%;
    background: var(--input); color: var(--inputFg);
    border: 1px solid var(--border); border-radius: 4px; padding: 3px 6px;
  }
  .toolbar button {
    background: var(--btn); color: var(--btnFg); border: none; cursor: pointer;
  }
  .toolbar button.ghost {
    background: transparent; color: var(--fg); border: 1px solid var(--border);
  }
  .body { display: flex; flex: 1; min-height: 0; }
  #chats {
    width: 132px; min-width: 100px; border-right: 1px solid var(--border);
    overflow-y: auto; padding: 4px; display: none;
  }
  #chats.open { display: block; }
  .chat-item {
    padding: 6px 8px; border-radius: 4px; cursor: pointer; margin-bottom: 2px;
    font-size: 11px; line-height: 1.3; word-break: break-word;
  }
  .chat-item:hover { background: var(--listHover); }
  .chat-item.active { background: var(--listActive); color: var(--listActiveFg); font-weight: 600; }
  .main { flex: 1; display: flex; flex-direction: column; min-width: 0; min-height: 0; }
  #title {
    padding: 6px 10px; font-size: 11px; color: var(--muted);
    border-bottom: 1px solid var(--border); white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
  }
  #msgs {
    flex: 1; overflow-y: auto; padding: 10px; display: flex; flex-direction: column; gap: 10px;
  }
  .bubble {
    max-width: 100%; padding: 8px 10px; border-radius: 8px; white-space: pre-wrap;
    word-break: break-word; line-height: 1.45; font-size: 12.5px;
  }
  .bubble.user {
    align-self: flex-end; background: var(--vscode-button-secondaryBackground, #3a3d41);
    color: var(--vscode-button-secondaryForeground, var(--fg));
  }
  .bubble.assistant {
    align-self: flex-start; background: var(--vscode-editor-inactiveSelectionBackground, rgba(127,127,127,.15));
  }
  .bubble.system {
    align-self: stretch; color: var(--muted); font-size: 11.5px;
    border: 1px dashed var(--border); background: transparent;
  }
  .bubble.trace {
    align-self: stretch; font-size: 11px; line-height: 1.35; white-space: pre-wrap;
    font-family: var(--vscode-editor-font-family, ui-monospace, Consolas, monospace);
    border: 1px solid rgba(100,160,255,.3); background: rgba(80,120,200,.08); color: var(--fg);
  }
  .bubble.trace .tag { color: var(--muted); font-size: 10px; margin-bottom: 3px; }
  .meta { margin-top: 6px; font-size: 10px; color: var(--muted); }
  .bubble.edits, .bubble.suggest {
    align-self: stretch; border: 1px solid rgba(120,180,120,.35); background: rgba(80,140,80,.08);
    padding: 8px 10px; border-radius: 8px; font-size: 11.5px;
  }
  .bubble.suggest { border-color: rgba(100,160,255,.4); background: rgba(80,120,200,.1); }
  .edit-file { margin: 6px 0; padding: 6px; border: 1px solid var(--border); border-radius: 4px; }
  .edit-file summary { cursor: pointer; font-weight: 600; }
  .edit-diff {
    margin-top: 6px; max-height: 180px; overflow: auto; white-space: pre-wrap;
    font-family: var(--vscode-editor-font-family, ui-monospace, Consolas, monospace);
    font-size: 10.5px; line-height: 1.35;
  }
  .edit-actions, .suggest-actions { display: flex; flex-wrap: wrap; gap: 4px; margin-top: 6px; }
  .edit-actions button, .suggest-actions button, .hunk-actions button {
    font: inherit; font-size: 11px; cursor: pointer;
    background: var(--btn); color: var(--btnFg); border: none; border-radius: 4px; padding: 3px 8px;
  }
  .edit-actions button.ghost, .suggest-actions button.ghost, .hunk-actions button.ghost {
    background: transparent; color: var(--fg); border: 1px solid var(--border);
  }
  .hunk { margin-top: 4px; padding: 4px; border-left: 2px solid var(--border); }
  .hunk-actions { display: flex; gap: 4px; margin-top: 2px; }
  .composer {
    border-top: 1px solid var(--border); padding: 8px; display: flex; flex-direction: column; gap: 6px;
  }
  #input {
    width: 100%; min-height: 64px; max-height: 160px; resize: vertical;
    background: var(--input); color: var(--inputFg);
    border: 1px solid var(--border); border-radius: 6px; padding: 8px; font: inherit;
  }
  .row { display: flex; gap: 6px; align-items: center; }
  .row button { flex: 0 0 auto; }
  #status { font-size: 11px; color: var(--muted); min-height: 14px; }
  #status.err { color: var(--vscode-errorForeground, #f44747); }
  .hint { font-size: 10px; color: var(--muted); }
  .chan { font-size: 9px; color: var(--muted); margin-bottom: 4px; text-transform: uppercase; }
  #help {
    display: none; padding: 8px 10px; border-bottom: 1px solid var(--border);
    font-size: 11px; line-height: 1.45; color: var(--muted); max-height: 40%; overflow-y: auto;
  }
  #help.open { display: block; }
  #help b { color: var(--fg); }
</style>
</head>
<body>
<div id="app">
  <div class="toolbar">
    <button class="ghost" id="btnChats" title="Чаты">Чаты</button>
    <button id="btnNew" title="Новый">+</button>
    <button class="ghost" id="btnHelp" title="Команды">☰</button>
    <select id="mode" title="Mode">
      <option value="ask">ask</option>
      <option value="plan">plan</option>
      <option value="agent">agent</option>
      <option value="debug">debug</option>
      <option value="multitask">multitask</option>
    </select>
    <select id="model" title="Model">
      <option value="auto">auto</option>
      <option value="nano">nano</option>
      <option value="cheap">cheap</option>
      <option value="standard">standard</option>
      <option value="strong">strong</option>
    </select>
    <select id="think" title="Think">
      <option value="auto">think auto</option>
      <option value="minimal">minimal</option>
      <option value="low">low</option>
      <option value="medium">medium</option>
      <option value="high">high</option>
    </select>
    <button class="ghost" id="btnUsage">$</button>
    <button class="ghost" id="btnOp">Op</button>
    <button class="ghost" id="btnRename" title="Rename">✎</button>
    <button class="ghost" id="btnDelete" title="Delete chat">🗑</button>
    <button class="ghost" id="btnContext" title="Context">ctx</button>
    <button class="ghost" id="btnBridge" title="Bridge">PC</button>
    <button class="ghost" id="btnRefresh">↻</button>
  </div>
  <div id="help">
    <b>Команды панели</b> (и slash в поле ввода)<br/>
    /chats — список (★ = sticky, общий с TG)<br/>
    /new Название — новый чат с именем<br/>
    /rename имя · /delete — переименовать / удалить<br/>
    /context — заполненность + uncompressed + summary<br/>
    /send текст — на это устройство<br/>
    /invite · /linkcode [email] · /token email<br/>
    /users · /user block|unblock|password|delete<br/>
    /usage · /prefs · /operator · /bridge · /help
  </div>
  <div class="body">
    <aside id="chats"></aside>
    <div class="main">
      <div id="title">AI Hub</div>
      <div id="msgs"></div>
      <div class="composer">
        <textarea id="input" placeholder="Сообщение…  /chats  /new  /help"></textarea>
        <div class="row">
          <button id="btnSend">Отправить</button>
          <button id="btnStop" class="ghost" style="display:none" title="Прервать">⏹ Стоп</button>
          <span class="hint">Enter — отправить · Shift+Enter — строка · /команды локально</span>
        </div>
        <div id="status"></div>
      </div>
    </div>
  </div>
</div>
<script nonce="${nonce}">
const vscode = acquireVsCodeApi();
const msgs = document.getElementById('msgs');
const chatsEl = document.getElementById('chats');
const titleEl = document.getElementById('title');
const input = document.getElementById('input');
const statusEl = document.getElementById('status');
const modeEl = document.getElementById('mode');
const modelEl = document.getElementById('model');
const thinkEl = document.getElementById('think');
let activeId = null;
let sending = false;

function setBusyUi(on) {
  sending = !!on;
  const stop = document.getElementById('btnStop');
  const send = document.getElementById('btnSend');
  if (stop) stop.style.display = on ? '' : 'none';
  if (send) send.disabled = !!on;
}

function setStatus(text, opts) {
  statusEl.textContent = text || '';
  statusEl.className = opts && opts.error ? 'err' : '';
  if (opts && opts.busy !== undefined) setBusyUi(!!opts.busy);
}

function addBubble(role, content, meta, channel) {
  const div = document.createElement('div');
  div.className = 'bubble ' + role;
  if (channel) {
    const ch = document.createElement('div');
    ch.className = 'chan';
    ch.textContent = channel;
    div.appendChild(ch);
  }
  const body = document.createElement('div');
  body.textContent = content || '';
  div.appendChild(body);
  if (meta) {
    const m = document.createElement('div');
    m.className = 'meta';
    m.textContent = meta;
    div.appendChild(m);
  }
  msgs.appendChild(div);
  msgs.scrollTop = msgs.scrollHeight;
}

function addTrace(kind, text) {
  const div = document.createElement('div');
  div.className = 'bubble trace';
  const tag = document.createElement('div');
  tag.className = 'tag';
  tag.textContent = kind === 'reasoning' ? '💭 reasoning' : '⚙️ tool';
  div.appendChild(tag);
  const body = document.createElement('div');
  body.textContent = text || '';
  div.appendChild(body);
  msgs.appendChild(div);
  msgs.scrollTop = msgs.scrollHeight;
}

let editsEl = null;
function renderPendingEdits(edits) {
  if (editsEl && editsEl.parentNode) editsEl.parentNode.removeChild(editsEl);
  editsEl = null;
  if (!edits || !edits.length) return;
  const wrap = document.createElement('div');
  wrap.className = 'bubble edits';
  editsEl = wrap;
  const title = document.createElement('div');
  title.innerHTML = '<b>Changes</b> · review / rollback';
  wrap.appendChild(title);
  const top = document.createElement('div');
  top.className = 'edit-actions';
  const accAll = document.createElement('button');
  accAll.textContent = 'Accept all';
  accAll.onclick = () => vscode.postMessage({ type: 'acceptAllEdits' });
  const rejAll = document.createElement('button');
  rejAll.className = 'ghost';
  rejAll.textContent = 'Reject all';
  rejAll.onclick = () => vscode.postMessage({ type: 'rejectAllEdits' });
  top.appendChild(accAll);
  top.appendChild(rejAll);
  wrap.appendChild(top);
  edits.forEach((e) => {
    const det = document.createElement('details');
    det.className = 'edit-file';
    det.open = edits.length === 1;
    const sum = document.createElement('summary');
    sum.textContent = (e.created ? '+ ' : '± ') + (e.path || e.id);
    det.appendChild(sum);
    const diff = document.createElement('div');
    diff.className = 'edit-diff';
    diff.textContent = e.diff || '';
    det.appendChild(diff);
    const acts = document.createElement('div');
    acts.className = 'edit-actions';
    const acc = document.createElement('button');
    acc.textContent = 'Accept file';
    acc.onclick = () => vscode.postMessage({ type: 'acceptEdit', id: e.id });
    const rej = document.createElement('button');
    rej.className = 'ghost';
    rej.textContent = 'Reject file';
    rej.onclick = () => vscode.postMessage({ type: 'rejectEdit', id: e.id });
    acts.appendChild(acc);
    acts.appendChild(rej);
    det.appendChild(acts);
    (e.hunks || []).forEach((h) => {
      const hk = document.createElement('div');
      hk.className = 'hunk';
      const prev = document.createElement('div');
      prev.className = 'edit-diff';
      prev.textContent = 'hunk #' + h.index + '\\n' + (h.preview || '');
      hk.appendChild(prev);
      const ha = document.createElement('div');
      ha.className = 'hunk-actions';
      const rh = document.createElement('button');
      rh.className = 'ghost';
      rh.textContent = 'Reject hunk';
      rh.onclick = () => vscode.postMessage({ type: 'rejectHunks', id: e.id, hunks: [h.index] });
      ha.appendChild(rh);
      hk.appendChild(ha);
      det.appendChild(hk);
    });
    wrap.appendChild(det);
  });
  msgs.appendChild(wrap);
  msgs.scrollTop = msgs.scrollHeight;
}

function renderSuggestMode(mode, reason, resend) {
  const wrap = document.createElement('div');
  wrap.className = 'bubble suggest';
  const t = document.createElement('div');
  t.textContent = 'Лучше Mode=' + mode + (reason ? ' — ' + reason : '');
  wrap.appendChild(t);
  const acts = document.createElement('div');
  acts.className = 'suggest-actions';
  const go = document.createElement('button');
  go.textContent = 'Переключить в ' + mode;
  go.onclick = () => vscode.postMessage({ type: 'switchMode', mode, resend: resend || '' });
  const goOnly = document.createElement('button');
  goOnly.className = 'ghost';
  goOnly.textContent = 'Только сменить';
  goOnly.onclick = () => vscode.postMessage({ type: 'switchMode', mode, resend: '' });
  acts.appendChild(go);
  acts.appendChild(goOnly);
  wrap.appendChild(acts);
  msgs.appendChild(wrap);
  msgs.scrollTop = msgs.scrollHeight;
}

function clearMsgs() { msgs.innerHTML = ''; editsEl = null; }

function renderChats(list, active) {
  chatsEl.innerHTML = '';
  (list || []).forEach(c => {
    const el = document.createElement('div');
    el.className = 'chat-item' + (c.id === active ? ' active' : '');
    el.textContent = c.title || c.id;
    el.title = c.id;
    el.onclick = () => vscode.postMessage({ type: 'selectChat', id: c.id });
    chatsEl.appendChild(el);
  });
}

function syncPrefs(p) {
  if (p.mode) modeEl.value = p.mode;
  if (p.model) modelEl.value = p.model;
  if (p.think) thinkEl.value = p.think;
}

function emitPrefs() {
  vscode.postMessage({
    type: 'setPrefs',
    mode: modeEl.value,
    model: modelEl.value,
    think: thinkEl.value,
  });
}

function send() {
  const text = input.value.trim();
  if (!text || sending) return;
  input.value = '';
  vscode.postMessage({ type: 'send', text });
}

document.getElementById('btnSend').onclick = send;
document.getElementById('btnStop').onclick = () => vscode.postMessage({ type: 'abort' });
document.getElementById('btnNew').onclick = () => vscode.postMessage({ type: 'newChat' });
document.getElementById('btnRefresh').onclick = () => vscode.postMessage({ type: 'refresh' });
document.getElementById('btnUsage').onclick = () => vscode.postMessage({ type: 'usage' });
document.getElementById('btnOp').onclick = () => vscode.postMessage({ type: 'operator', action: 'status' });
document.getElementById('btnRename').onclick = () => vscode.postMessage({ type: 'rename', title: '' });
document.getElementById('btnDelete').onclick = () => vscode.postMessage({ type: 'deleteChat' });
document.getElementById('btnContext').onclick = () => vscode.postMessage({ type: 'context' });
document.getElementById('btnBridge').onclick = () => vscode.postMessage({ type: 'slash', cmd: 'bridge' });
document.getElementById('btnHelp').onclick = () => document.getElementById('help').classList.toggle('open');
document.getElementById('btnChats').onclick = () => {
  chatsEl.classList.toggle('open');
  if (chatsEl.classList.contains('open')) vscode.postMessage({ type: 'slash', cmd: 'chats' });
};
modeEl.onchange = emitPrefs;
modelEl.onchange = emitPrefs;
thinkEl.onchange = emitPrefs;
input.addEventListener('keydown', (e) => {
  if (e.key === 'Enter' && !e.shiftKey) {
    e.preventDefault();
    send();
  }
});

window.addEventListener('message', (event) => {
  const m = event.data || {};
  switch (m.type) {
    case 'prefs': syncPrefs(m); break;
    case 'chats':
      activeId = m.activeId;
      renderChats(m.chats, m.activeId);
      break;
    case 'showChats':
      chatsEl.classList.add('open');
      break;
    case 'conversation':
      activeId = m.id;
      titleEl.textContent = m.title || m.id || 'Чат';
      clearMsgs();
      (m.messages || []).forEach(x => addBubble(
        x.role === 'user' ? 'user' : (x.role === 'system' ? 'system' : 'assistant'),
        x.content,
        '',
        x.channel || ''
      ));
      break;
    case 'conversationTitle':
      titleEl.textContent = m.title || titleEl.textContent;
      break;
    case 'showHelp':
      document.getElementById('help').classList.add('open');
      break;
    case 'ready':
      titleEl.textContent = m.title || 'Новый чат';
      clearMsgs();
      break;
    case 'user':
      addBubble('user', m.content);
      break;
    case 'assistant':
      addBubble('assistant', m.content, m.footer || (m.tier ? ('tier=' + m.tier) : ''));
      if (m.conversationId) activeId = m.conversationId;
      break;
    case 'system':
      addBubble('system', m.text);
      break;
    case 'trace':
      addTrace(m.kind || 'tool', m.text || '');
      break;
    case 'pendingEdits':
      renderPendingEdits(m.edits || []);
      break;
    case 'suggestMode':
      renderSuggestMode(m.mode || '', m.reason || '', m.resend || '');
      break;
    case 'status':
      setStatus(m.text, { error: m.error, busy: m.busy });
      break;
    case 'busy':
      setBusyUi(!!m.busy);
      break;
  }
});

vscode.postMessage({ type: 'ready' });
</script>
</body>
</html>`;
  }
}
