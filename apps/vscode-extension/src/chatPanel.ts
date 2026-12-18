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
import { parseInbound, sanitizeOutboundText } from "./messages";
import { pathLooksSensitive } from "./paths";
import { handleSlash } from "./slashCommands";
import { buildWebviewHtml } from "./webviewHtml";

function workspaceRoot(): string | undefined {
  return vscode.workspace.workspaceFolders?.[0]?.uri.fsPath;
}

const CONV_KEY = "aihub.conversationId";

export type ChatHost = {
  getConv: () => string | undefined;
  setConv: (id: string | undefined) => Thenable<void>;
};

const AGENT_KEY = "aihub.agentId";

export class ChatViewProvider implements vscode.WebviewViewProvider {
  public static readonly viewType = "aihub.chatView";

  private view?: vscode.WebviewView;
  private busy = false;
  private chatAbort?: AbortController;
  private pendingAttachment?: { path: string; chars: number; preview: string };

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
      localResourceRoots: [
        vscode.Uri.joinPath(this.context.extensionUri, "media", "webview"),
      ],
    };
    webviewView.webview.html = buildWebviewHtml(
      webviewView.webview,
      this.context.extensionUri
    );
    webviewView.webview.onDidReceiveMessage((msg) => {
      void this.onMessage(msg);
    });
    void this.bootstrap();
  }

  reveal() {
    void vscode.commands.executeCommand("aihub.chatView.focus");
  }

  post(payload: Record<string, unknown>) {
    const next = { ...payload };
    if (typeof next.text === "string") next.text = sanitizeOutboundText(next.text);
    if (typeof next.content === "string") next.content = sanitizeOutboundText(next.content);
    if (typeof next.summary === "string") next.summary = sanitizeOutboundText(next.summary);
    void this.view?.webview.postMessage(next);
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
      const agentId = this.context.workspaceState.get<string>(AGENT_KEY) || "";
      this.post({
        type: "prefs",
        mode,
        model,
        think,
        agent: agentId,
        role: me?.role || "",
        email: me?.email || "",
      });
      await this.refreshAgents();
      await this.refreshChats();
      this.pushAttachmentPreview();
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

  private async refreshAgents() {
    try {
      const agents = (await api("GET", "/api/v1/agents")) as Array<{
        id: string;
        name: string;
        category?: string;
      }>;
      const selected = this.context.workspaceState.get<string>(AGENT_KEY) || "";
      this.post({
        type: "agents",
        agents: agents.map((a) => ({
          id: String(a.id),
          name: a.name || a.id,
          category: a.category || "",
        })),
        selected,
      });
    } catch {
      this.post({ type: "agents", agents: [], selected: "" });
    }
  }

  private pushAttachmentPreview() {
    const editor = vscode.window.activeTextEditor;
    if (!editor || editor.selection.isEmpty) {
      this.pendingAttachment = undefined;
      this.post({ type: "attachment", clear: true });
      return;
    }
    if (pathLooksSensitive(editor.document.fileName)) {
      this.pendingAttachment = undefined;
      this.post({ type: "attachment", clear: true });
      return;
    }
    const sel = editor.document.getText(editor.selection).slice(0, 4000);
    this.pendingAttachment = {
      path: editor.document.fileName,
      chars: sel.length,
      preview: sel.slice(0, 120).replace(/\s+/g, " "),
    };
    this.post({
      type: "attachment",
      path: this.pendingAttachment.path,
      chars: this.pendingAttachment.chars,
      preview: this.pendingAttachment.preview,
    });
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

  private async onMessage(raw: unknown) {
    const parsed = parseInbound(raw);
    if ("error" in parsed) {
      this.post({ type: "status", text: `Blocked message: ${parsed.error}`, error: true });
      return;
    }
    const msg = parsed;
    const type = msg.type;
    if (type === "ready") {
      await this.bootstrap();
      return;
    }
    if (type === "refresh") {
      await this.bootstrap();
      return;
    }
    if (type === "openExternal") {
      const url = String(msg.url || "");
      if (/^https?:\/\//i.test(url)) {
        await vscode.env.openExternal(vscode.Uri.parse(url));
      }
      return;
    }
    if (type === "openFile") {
      await this.openWorkspaceFile(String(msg.path || ""), msg.line ? Number(msg.line) : undefined);
      return;
    }
    if (type === "archiveChat") {
      await this.archiveChat();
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
    if (type === "setAgent") {
      const id = String(msg.id || "").trim();
      await this.context.workspaceState.update(AGENT_KEY, id || undefined);
      this.post({ type: "prefs", agent: id });
      this.post({ type: "system", text: id ? `Agent → ${id}` : "Agent → auto-route" });
      return;
    }
    if (type === "attachFile") {
      this.pushAttachmentPreview();
      return;
    }
    if (type === "clearAttachment") {
      this.pendingAttachment = undefined;
      this.post({ type: "attachment", clear: true });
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
    const em =
      email.trim() ||
      (await vscode.window.showInputBox({ prompt: "Email нового пользователя" })) ||
      "";
    if (!em.trim()) return;
    try {
      const data = await api("POST", "/api/v1/users/invite", {
        email: em.trim(),
        password: password || null,
        role: "member",
        with_link: true,
      });
      const link = data.link_code ? `\nlink: /link ${data.link_code} (~${data.link_expires_hint || "15m"})` : "";
      // Never put passwords into the webview DOM — clipboard + host notification only
      if (data.password) {
        await vscode.env.clipboard.writeText(String(data.password));
        void vscode.window.showInformationMessage(
          `User ${data.email} created · temporary password copied to clipboard`
        );
      }
      this.post({
        type: "system",
        text:
          `✅ Пользователь создан\nemail: ${data.email}\nrole: ${data.role}` +
          `${link}\nПароль скопирован в буфер (не показывается в панели).`,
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
      const pair = `access:\n${data.access_token}\n\nrefresh:\n${data.refresh_token}`;
      await vscode.env.clipboard.writeText(pair);
      void vscode.window.showInformationMessage(
        `Tokens for ${data.email} (${data.role}) copied to clipboard — paste into «AI Hub: Import Tokens»`
      );
      // Never put access/refresh into the webview DOM
      this.post({
        type: "system",
        text: `🎟 Токены для ${data.email} (${data.role}) скопированы в буфер. Import: «AI Hub: Import Tokens».`,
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
    const agent = msg.agent as string | undefined;
    if (mode) await cfg().update("sessionMode", mode, vscode.ConfigurationTarget.Global);
    if (model) await cfg().update("modelPref", model, vscode.ConfigurationTarget.Global);
    if (think) await cfg().update("thinking", think, vscode.ConfigurationTarget.Global);
    if (agent !== undefined) {
      await this.context.workspaceState.update(AGENT_KEY, agent || undefined);
    }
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
      agent: this.context.workspaceState.get<string>(AGENT_KEY) || "",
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
    await handleSlash(
      {
        post: (p) => this.post(p),
        api,
        prefsSummary: () =>
          `Сейчас: mode=${cfg().get("sessionMode")} model=${cfg().get("modelPref")} think=${cfg().get("thinking")} — меняйте в панели сверху.`,
        refreshChats: () => this.refreshChats(),
        newChat: (t) => this.newChat(t),
        renameChat: (t) => this.renameChat(t),
        deliverToDevice: (t) => this.deliverToDevice(t),
        inviteUser: (e, pw) => this.inviteUser(e, pw),
        issueLinkCode: (e) => this.issueLinkCode(e),
        issueTokens: (e) => this.issueTokens(e),
        deleteChat: () => this.deleteChat(),
        showContext: () => this.showContext(),
        showUsage: () => this.showUsage(),
        operator: (a) => this.operator(a),
        startBridge: () => {
          void vscode.commands.executeCommand("aihub.startBridge");
        },
      },
      cmd,
      arg
    );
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

    this.pushAttachmentPreview();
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
    const agentId = this.context.workspaceState.get<string>(AGENT_KEY) || "";
    const message = selection
      ? `${text}\n\n\`\`\`\n${selection.slice(0, 4000)}\n\`\`\``
      : text;

    this.busy = true;
    this.chatAbort?.abort();
    this.chatAbort = new AbortController();
    const signal = this.chatAbort.signal;
    markBridgeBusy();
    this.post({ type: "user", content: text });
    if (selection) {
      this.post({
        type: "system",
        text: `📎 Context: ${filePath || "selection"} · ${Math.min(selection.length, 4000)} chars`,
      });
    }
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
          auto_route: !agentId,
          agent_id: agentId || null,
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
      for (let ti = 0; ti < trace.length; ti++) {
        const step = trace[ti];
        if (!step || typeof step !== "object") continue;
        const ok = (step as any).ok !== false;
        const tool = String((step as any).tool || "?");
        const args = String((step as any).args || "");
        const result = String((step as any).result || "");
        const durationMs =
          typeof (step as any).duration_ms === "number"
            ? Number((step as any).duration_ms)
            : typeof (step as any).durationMs === "number"
              ? Number((step as any).durationMs)
              : undefined;
        const id = String((step as any).id || `tool-${ti}-${tool}`);
        this.post({
          type: "tool",
          id,
          name: tool,
          state: ok ? "success" : "failure",
          durationMs,
          summary: `${args}${result ? ` → ${result}` : ""}`.slice(0, 400),
        });
      }
      this.pendingAttachment = undefined;
      this.post({ type: "attachment", clear: true });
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

  private async openWorkspaceFile(relOrAbs: string, line?: number) {
    const root = workspaceRoot();
    if (!relOrAbs) return;
    try {
      let uri = vscode.Uri.file(relOrAbs);
      if (root && !relOrAbs.match(/^[A-Za-z]:[\\/]/) && !relOrAbs.startsWith("/")) {
        uri = vscode.Uri.joinPath(vscode.Uri.file(root), relOrAbs);
      }
      const doc = await vscode.workspace.openTextDocument(uri);
      const editor = await vscode.window.showTextDocument(doc, { preview: true });
      if (line && line > 0) {
        const pos = new vscode.Position(Math.max(0, line - 1), 0);
        editor.selection = new vscode.Selection(pos, pos);
        editor.revealRange(new vscode.Range(pos, pos));
      }
    } catch (err: any) {
      this.post({ type: "status", text: String(err?.message || err), error: true });
    }
  }

  private async archiveChat() {
    if (!ensureToken()) return;
    const id = this.host.getConv();
    if (!id) {
      this.post({ type: "status", text: "Нет активного чата", error: true });
      return;
    }
    try {
      await api("PATCH", `/api/v1/conversations/${id}`, {
        title: undefined,
        archived: true,
      }).catch(async () => {
        // Fallback: rename with archive prefix if API has no archived field
        const list = (await api("GET", "/api/v1/conversations")) as Array<{
          id: string;
          title: string;
        }>;
        const cur = list.find((c) => String(c.id) === id);
        const title = cur?.title || id.slice(0, 8);
        if (!title.startsWith("[archived]")) {
          await api("PATCH", `/api/v1/conversations/${id}`, {
            title: `[archived] ${title}`.slice(0, 120),
          });
        }
      });
      this.post({ type: "system", text: "📦 Чат помечен как archived" });
      await this.refreshChats();
    } catch (err: any) {
      this.post({ type: "status", text: String(err?.message || err), error: true });
    }
  }
}

