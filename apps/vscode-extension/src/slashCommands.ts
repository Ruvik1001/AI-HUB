/**
 * Slash-command dispatch for the chat panel.
 * Keeps admin/user/ops commands out of the webview host class body.
 * Headless-testable: no vscode / api module imports.
 */

export type SlashHost = {
  post: (payload: Record<string, unknown>) => void;
  api: (method: string, path: string, body?: unknown) => Promise<any>;
  prefsSummary: () => string;
  refreshChats: () => Promise<void>;
  newChat: (titleHint?: string) => Promise<void>;
  renameChat: (title: string) => Promise<void>;
  deliverToDevice: (text: string) => Promise<void>;
  inviteUser: (email: string, password?: string) => Promise<void>;
  issueLinkCode: (email?: string) => Promise<void>;
  issueTokens: (email: string) => Promise<void>;
  deleteChat: () => Promise<void>;
  showContext: () => Promise<void>;
  showUsage: () => Promise<void>;
  operator: (action: string) => Promise<void>;
  startBridge: () => void;
};

export async function handleSlash(host: SlashHost, cmd: string, arg: string): Promise<void> {
  const c = cmd.toLowerCase().replace(/^\//, "");
  if (c === "help" || c === "?") {
    host.post({ type: "showHelp" });
    host.post({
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
    await host.refreshChats();
    host.post({ type: "showChats" });
    host.post({
      type: "system",
      text: "Список чатов слева — кликните, чтобы переключить (★ sticky общий с TG).",
    });
    return;
  }
  if (c === "new" || c === "newchat") {
    await host.newChat(arg || undefined);
    return;
  }
  if (c === "rename") {
    await host.renameChat(arg);
    return;
  }
  if (c === "send" || c === "deliver") {
    if (!arg.trim()) {
      host.post({ type: "system", text: "Использование: /send текст для уведомления на ПК" });
      return;
    }
    await host.deliverToDevice(arg);
    return;
  }
  if (c === "invite") {
    const parts = arg.trim().split(/\s+/);
    if (!parts[0]) {
      host.post({ type: "system", text: "Использование: /invite user@email.com [password]" });
      return;
    }
    await host.inviteUser(parts[0], parts[1]);
    return;
  }
  if (c === "linkcode" || c === "link-code" || c === "tgcode") {
    await host.issueLinkCode(arg.trim() || undefined);
    return;
  }
  if (c === "token" || c === "tokens") {
    const email = arg.trim().split(/\s+/)[0];
    if (!email) {
      host.post({ type: "system", text: "Использование: /token user@email.com" });
      return;
    }
    await host.issueTokens(email);
    return;
  }
  if (c === "delete" || c === "del" || c === "rm") {
    await host.deleteChat();
    return;
  }
  if (c === "context" || c === "ctx") {
    await host.showContext();
    return;
  }
  if (c === "users") {
    try {
      const rows = (await host.api("GET", "/api/v1/users")) as Array<{
        email: string;
        role: string;
        is_active: boolean;
        display_name: string;
      }>;
      host.post({
        type: "system",
        text: rows
          .map((u) => `${u.is_active ? "✅" : "🚫"} ${u.email} · ${u.role} · ${u.display_name}`)
          .join("\n"),
      });
    } catch (err: any) {
      host.post({ type: "status", text: String(err?.message || err), error: true });
    }
    return;
  }
  if (c === "user") {
    const parts = arg.trim().split(/\s+/);
    const act = (parts[0] || "").toLowerCase();
    const email = parts[1] || "";
    if (!email) {
      host.post({
        type: "system",
        text: "/user block|unblock|password|delete email [NEWPASS]",
      });
      return;
    }
    try {
      if (act === "delete" || act === "del") {
        const list = (await host.api("GET", "/api/v1/users")) as Array<{
          id: string;
          email: string;
        }>;
        const hit = list.find((u) => u.email.toLowerCase() === email.toLowerCase());
        if (!hit) throw new Error("user not found");
        await host.api("DELETE", `/api/v1/users/${hit.id}`);
        host.post({ type: "system", text: `🗑 Удалён ${email}` });
        return;
      }
      if (act === "block" || act === "unblock" || act === "password" || act === "pass") {
        const list = (await host.api("GET", "/api/v1/users")) as Array<{
          id: string;
          email: string;
        }>;
        const hit = list.find((u) => u.email.toLowerCase() === email.toLowerCase());
        if (!hit) throw new Error("user not found");
        const patch: Record<string, unknown> = {};
        if (act === "block") patch.is_active = false;
        if (act === "unblock") patch.is_active = true;
        if (act === "password" || act === "pass") {
          if (!parts[2] || parts[2].length < 8) throw new Error("password min 8");
          patch.password = parts[2];
        }
        await host.api("PATCH", `/api/v1/users/${hit.id}`, patch);
        host.post({ type: "system", text: `OK ${act} ${email}` });
        return;
      }
      host.post({ type: "system", text: "block|unblock|password|delete" });
    } catch (err: any) {
      host.post({ type: "status", text: String(err?.message || err), error: true });
    }
    return;
  }
  if (c === "bridge") {
    host.startBridge();
    host.post({ type: "system", text: "PC Bridge polling включён." });
    return;
  }
  if (c === "usage") {
    await host.showUsage();
    return;
  }
  if (c === "prefs") {
    host.post({
      type: "system",
      text: host.prefsSummary(),
    });
    return;
  }
  if (c === "operator" || c === "op") {
    const a = (arg || "status").toLowerCase();
    if (a === "on" || a === "enable") await host.operator("enable");
    else if (a === "off" || a === "disable") await host.operator("disable");
    else await host.operator("status");
    return;
  }
  host.post({ type: "system", text: `Неизвестная команда /${c}. /help — список.` });
}
