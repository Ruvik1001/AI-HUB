"use client";

import { FormEvent, useEffect, useMemo, useState } from "react";
import { api, getToken, setToken } from "../lib/api";

type Agent = { id: string; name: string; goal: string; model_tier: string; category: string };
type ChatMsg = {
  role: "user" | "assistant" | "trace" | "suggest";
  content: string;
  footer?: string;
  kind?: string;
  suggestMode?: string;
  resend?: string;
};
type Usage = {
  daily_spend: number;
  monthly_spend: number;
  hub_monthly_spend: number;
  limits: { daily_usd: number; monthly_usd: number; hub_monthly_usd: number };
};
type Conv = { id: string; title: string; session_mode: string; model_tier: string };
type Prefs = {
  preferred_model_tier: string;
  thinking_level: string;
  default_session_mode: string;
};

const MODES = ["ask", "plan", "agent", "debug", "multitask"] as const;
const TIERS = ["auto", "nano", "cheap", "standard", "strong"] as const;
const THINK = ["auto", "minimal", "low", "medium", "high"] as const;

export default function HomePage() {
  const [email, setEmail] = useState("owner@example.com");
  const [password, setPassword] = useState("");
  const [authed, setAuthed] = useState(false);
  const [me, setMe] = useState<{
    email: string;
    role: string;
    operator_mode_enabled: boolean;
    preferred_model_tier?: string;
    thinking_level?: string;
  } | null>(null);
  const [agents, setAgents] = useState<Agent[]>([]);
  const [chats, setChats] = useState<Conv[]>([]);
  const [mode, setMode] = useState<(typeof MODES)[number]>("ask");
  const [modelPref, setModelPref] = useState<string>("auto");
  const [thinking, setThinking] = useState<string>("auto");
  const [agentId, setAgentId] = useState<string>("");
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [input, setInput] = useState("");
  const [messages, setMessages] = useState<ChatMsg[]>([]);
  const [usage, setUsage] = useState<Usage | null>(null);
  const [tier, setTier] = useState("—");
  const [error, setError] = useState("");
  const [profileNotes, setProfileNotes] = useState("");
  const [operatorOn, setOperatorOn] = useState(false);
  const [tgCode, setTgCode] = useState<string | null>(null);
  const [tgHint, setTgHint] = useState("");
  const [balances, setBalances] = useState<unknown>(null);
  const [pendingFileIds, setPendingFileIds] = useState<string[]>([]);
  const [fileNote, setFileNote] = useState("");
  const [adminEmail, setAdminEmail] = useState("");
  const [adminPassword, setAdminPassword] = useState("");
  const [adminOut, setAdminOut] = useState("");

  const agentOptions = useMemo(
    () => [{ id: "", name: "Auto-route" }, ...agents],
    [agents]
  );

  useEffect(() => {
    if (getToken()) {
      setAuthed(true);
      void bootstrap();
    }
  }, []);

  async function bootstrap() {
    try {
      const user = await api<{
        email: string;
        role: string;
        operator_mode_enabled: boolean;
        preferred_model_tier?: string;
        thinking_level?: string;
        default_session_mode?: string;
      }>("/api/v1/me");
      setMe(user);
      setOperatorOn(user.operator_mode_enabled);
      if (user.default_session_mode) setMode(user.default_session_mode as (typeof MODES)[number]);
      setModelPref(user.preferred_model_tier || "auto");
      setThinking(user.thinking_level || "auto");
      try {
        const prefs = await api<Prefs>("/api/v1/me/prefs");
        setModelPref(prefs.preferred_model_tier || "auto");
        setThinking(prefs.thinking_level || "auto");
        if (prefs.default_session_mode) setMode(prefs.default_session_mode as (typeof MODES)[number]);
      } catch {
        /* older API */
      }
      const list = await api<Agent[]>("/api/v1/agents");
      setAgents(list);
      const u = await api<Usage>("/api/v1/usage/summary");
      setUsage(u);
      const profile = await api<{ notes: string }>("/api/v1/profile");
      setProfileNotes(profile.notes || "");
      await refreshChats();
    } catch (e) {
      setAuthed(false);
      setToken(null);
      setError(String(e));
    }
  }

  async function refreshChats() {
    try {
      const list = await api<Conv[]>("/api/v1/conversations");
      setChats(list);
    } catch {
      setChats([]);
    }
  }

  async function savePrefs(patch: Partial<Prefs & { default_session_mode: string }>) {
    setError("");
    try {
      const prefs = await api<Prefs>("/api/v1/me/prefs", { method: "PUT", json: patch });
      setModelPref(prefs.preferred_model_tier);
      setThinking(prefs.thinking_level);
      if (prefs.default_session_mode) setMode(prefs.default_session_mode as (typeof MODES)[number]);
    } catch (err) {
      setError(String(err));
    }
  }

  async function onAuth(e: FormEvent, kind: "login" | "register") {
    e.preventDefault();
    setError("");
    try {
      const path = kind === "login" ? "/api/v1/auth/login" : "/api/v1/auth/register";
      const tok = await api<{ access_token: string }>(path, {
        method: "POST",
        json: { email, password, display_name: "Owner" },
      });
      setToken(tok.access_token);
      setAuthed(true);
      await bootstrap();
    } catch (err) {
      setError(String(err));
    }
  }

  async function newChat() {
    setError("");
    try {
      const c = await api<Conv>("/api/v1/conversations", {
        method: "POST",
        json: { title: `Chat ${new Date().toLocaleString()}`, session_mode: mode },
      });
      setConversationId(c.id);
      setMessages([]);
      setPendingFileIds([]);
      setFileNote("");
      await refreshChats();
    } catch (err) {
      setError(String(err));
    }
  }

  async function selectChat(id: string) {
    setConversationId(id);
    setMessages([]);
    setPendingFileIds([]);
    setFileNote(`Переключились на чат ${id.slice(0, 8)}… (история на сервере, UI показывает новые сообщения)`);
  }

  async function deleteChat(id: string) {
    setError("");
    try {
      await api(`/api/v1/conversations/${id}`, { method: "DELETE" });
      if (conversationId === id) {
        setConversationId(null);
        setMessages([]);
      }
      await refreshChats();
    } catch (err) {
      setError(String(err));
    }
  }

  async function onFile(file: File | null) {
    if (!file) return;
    setError("");
    setFileNote(`Загрузка ${file.name}…`);
    try {
      const buf = await file.arrayBuffer();
      const bytes = new Uint8Array(buf);
      let hex = "";
      for (let i = 0; i < bytes.length; i++) hex += bytes[i].toString(16).padStart(2, "0");
      const res = await api<{
        file_id: string;
        md_file_id?: string | null;
        filename: string;
        preview?: string;
      }>("/api/v1/files/upload", {
        method: "POST",
        json: {
          filename: file.name,
          content_type: file.type || "application/octet-stream",
          content_hex: hex,
        },
      });
      const ids = [res.file_id, res.md_file_id].filter(Boolean) as string[];
      setPendingFileIds((prev) => [...prev, ...ids]);
      setFileNote(
        `Прикреплено: ${res.filename}` +
          (res.md_file_id ? ` → MD twin` : "") +
          (res.preview ? `\n${res.preview.slice(0, 280)}…` : "")
      );
    } catch (err) {
      setError(String(err));
      setFileNote("");
    }
  }

  async function sendChat(e: FormEvent) {
    e.preventDefault();
    if (!input.trim() && pendingFileIds.length === 0) return;
    const text = input.trim() || "Просмотри прикреплённые файлы.";
    setInput("");
    setMessages((m) => [...m, { role: "user", content: text }]);
    const fileIds = [...pendingFileIds];
    setPendingFileIds([]);
    try {
      const res = await api<{
        conversation_id: string;
        reply: string;
        tier: string;
        agent_id: string | null;
        usage_footer?: string;
        thinking_level?: string;
        model_pref?: string;
        reasoning?: string | null;
        tool_trace?: Array<{ tool?: string; ok?: boolean; args?: string; result?: string }> | null;
        suggested_mode?: string | null;
        suggested_mode_reason?: string | null;
      }>("/api/v1/chat", {
        method: "POST",
        json: {
          conversation_id: conversationId,
          message: text,
          session_mode: mode,
          agent_id: agentId || null,
          channel: "web",
          auto_route: !agentId,
          file_ids: fileIds.length ? fileIds : undefined,
          thinking_level: thinking === "auto" ? null : thinking,
          model_tier: modelPref === "auto" ? null : modelPref,
        },
      });
      setConversationId(res.conversation_id);
      setTier(res.tier);
      const extras: ChatMsg[] = [];
      if (res.reasoning?.trim()) {
        extras.push({ role: "trace", kind: "reasoning", content: res.reasoning.trim() });
      }
      for (const step of res.tool_trace || []) {
        const ok = step.ok !== false;
        extras.push({
          role: "trace",
          kind: "tool",
          content: `${ok ? "✅" : "❌"} ${step.tool || "?"} ${step.args || ""}${
            step.result ? ` → ${step.result}` : ""
          }`,
        });
      }
      const writes = (res.tool_trace || []).filter(
        (s) => s.tool === "local_write" || s.tool === "local_apply_patch"
      );
      if (writes.length) {
        extras.push({
          role: "trace",
          kind: "tool",
          content: `📝 ${writes.length} PC edit(s) — open VS Code for diff / Accept / Reject`,
        });
      }
      if (res.suggested_mode && res.suggested_mode !== mode) {
        extras.push({
          role: "suggest",
          content: res.suggested_mode_reason || `Лучше Mode=${res.suggested_mode}`,
          suggestMode: res.suggested_mode,
          resend: text,
        });
      }
      setMessages((m) => [
        ...m,
        ...extras,
        { role: "assistant", content: res.reply, footer: res.usage_footer || undefined },
      ]);
      setFileNote("");
      const u = await api<Usage>("/api/v1/usage/summary");
      setUsage(u);
      await refreshChats();
    } catch (err) {
      setError(String(err));
    }
  }

  async function saveProfile() {
    await api("/api/v1/profile", {
      method: "PUT",
      json: { notes: profileNotes, default_session_mode: mode },
    });
    await savePrefs({ default_session_mode: mode });
  }

  async function toggleOperator() {
    if (operatorOn) {
      await api("/api/v1/operator/disable", { method: "POST" });
      setOperatorOn(false);
    } else {
      await api("/api/v1/operator/enable", {
        method: "POST",
        json: { password, ttl_minutes: 60 },
      });
      setOperatorOn(true);
    }
  }

  async function exportUsage(fmt: "json" | "csv") {
    const data = await api<unknown>(`/api/v1/usage/export?fmt=${fmt}&days=30`);
    const blob = new Blob(
      [typeof data === "string" ? data : JSON.stringify(data, null, 2)],
      { type: fmt === "csv" ? "text/csv" : "application/json" }
    );
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `usage.${fmt}`;
    a.click();
  }

  async function getTelegramLinkCode() {
    setError("");
    try {
      const res = await api<{ code: string; expires_hint?: string }>(
        "/api/v1/channels/telegram/link-code",
        { method: "POST" }
      );
      setTgCode(res.code);
      setTgHint(res.expires_hint || "15m");
    } catch (err) {
      setError(String(err));
    }
  }

  const isAdmin = me?.role === "owner" || me?.role === "admin";

  async function adminInvite() {
    setError("");
    setAdminOut("");
    try {
      const res = await api<{
        email: string;
        password: string;
        role: string;
        link_code?: string;
        link_expires_hint?: string;
      }>("/api/v1/users/invite", {
        method: "POST",
        json: {
          email: adminEmail.trim(),
          password: adminPassword.trim() || null,
          role: "member",
          with_link: true,
        },
      });
      setAdminOut(
        `OK ${res.email}\npass: ${res.password}\nrole: ${res.role}` +
          (res.link_code ? `\n/link ${res.link_code} (~${res.link_expires_hint || "15m"})` : "")
      );
      setAdminPassword("");
    } catch (err) {
      setError(String(err));
    }
  }

  async function adminLinkCode() {
    setError("");
    setAdminOut("");
    try {
      const res = await api<{
        email: string;
        link_code: string;
        expires_hint?: string;
        usage?: string;
      }>("/api/v1/users/link-code", {
        method: "POST",
        json: { email: adminEmail.trim() || null },
      });
      setAdminOut(`${res.email}\n${res.usage || `/link ${res.link_code}`}\n(~${res.expires_hint || "15m"})`);
      setTgCode(res.link_code);
      setTgHint(res.expires_hint || "15m");
    } catch (err) {
      setError(String(err));
    }
  }

  async function adminIssueTokens() {
    setError("");
    setAdminOut("");
    if (!adminEmail.trim()) {
      setError("Укажите email для токенов");
      return;
    }
    try {
      const res = await api<{
        email: string;
        role: string;
        access_token: string;
        refresh_token: string;
      }>("/api/v1/users/tokens", {
        method: "POST",
        json: { email: adminEmail.trim() },
      });
      setAdminOut(
        `${res.email} · ${res.role}\naccess:\n${res.access_token}\nrefresh:\n${res.refresh_token}`
      );
    } catch (err) {
      setError(String(err));
    }
  }

  async function loadBalances() {
    try {
      setBalances(await api("/api/v1/providers/balances"));
    } catch (err) {
      setError(String(err));
    }
  }

  if (!authed) {
    return (
      <main style={{ maxWidth: 480, margin: "10vh auto", padding: "1rem" }}>
        <h1 style={{ fontSize: "2rem", marginBottom: "0.25rem" }}>AI Hub Factory</h1>
        <p className="muted">Cost-first team hub · Plan / Ask / Agent / Debug</p>
        <form className="panel stack" style={{ marginTop: "1.5rem" }} onSubmit={(e) => onAuth(e, "login")}>
          <label className="stack">
            <span className="muted">Email</span>
            <input value={email} onChange={(e) => setEmail(e.target.value)} />
          </label>
          <label className="stack">
            <span className="muted">Password</span>
            <input type="password" value={password} onChange={(e) => setPassword(e.target.value)} />
          </label>
          {error && <p style={{ color: "var(--danger)" }}>{error}</p>}
          <div className="row">
            <button type="submit">Sign in</button>
            <button type="button" className="secondary" onClick={(e) => onAuth(e as unknown as FormEvent, "register")}>
              Register
            </button>
          </div>
        </form>
      </main>
    );
  }

  return (
    <main style={{ maxWidth: 1200, margin: "0 auto", padding: "1.25rem" }}>
      <header className="row" style={{ justifyContent: "space-between", marginBottom: "1rem" }}>
        <div>
          <h1 style={{ margin: 0, fontSize: "1.6rem" }}>AI Hub Factory</h1>
          <p className="muted" style={{ margin: 0 }}>
            {me?.email} · {me?.role}
            {operatorOn && <span className="pill operator" style={{ marginLeft: 8 }}>Operator Mode</span>}
          </p>
        </div>
        <div className="row">
          <span className="pill">mode: {mode}</span>
          <span className="pill">model: {modelPref}</span>
          <span className="pill">think: {thinking}</span>
          <span className="pill">tier: {tier}</span>
          {usage && (
            <span className="pill">
              ${usage.daily_spend.toFixed(4)} / ${usage.limits.daily_usd} today
            </span>
          )}
          <button className="secondary" onClick={() => { setToken(null); setAuthed(false); }}>
            Sign out
          </button>
        </div>
      </header>

      <div style={{ display: "grid", gridTemplateColumns: "220px 1fr 280px", gap: "1rem" }}>
        <aside className="panel stack" style={{ maxHeight: "75vh", overflow: "auto" }}>
          <div className="row" style={{ justifyContent: "space-between" }}>
            <strong>Chats</strong>
            <button type="button" className="secondary" onClick={() => void newChat()}>+</button>
          </div>
          {chats.length === 0 && <p className="muted" style={{ fontSize: 13 }}>Пока пусто</p>}
          {chats.map((c) => (
            <div
              key={c.id}
              className="panel"
              style={{
                background: conversationId === c.id ? "#13231f" : "#0e1626",
                cursor: "pointer",
                padding: "0.5rem",
              }}
              onClick={() => void selectChat(c.id)}
            >
              <div style={{ fontSize: 13 }}>{c.title || c.id.slice(0, 8)}</div>
              <div className="muted" style={{ fontSize: 11 }}>{c.session_mode} · {c.model_tier}</div>
              <button
                type="button"
                className="secondary"
                style={{ marginTop: 6, fontSize: 11 }}
                onClick={(e) => {
                  e.stopPropagation();
                  void deleteChat(c.id);
                }}
              >
                delete
              </button>
            </div>
          ))}
        </aside>

        <section className="panel stack" style={{ minHeight: "70vh" }}>
          <div className="row">
            <select
              value={mode}
              onChange={(e) => {
                const v = e.target.value as (typeof MODES)[number];
                setMode(v);
                void savePrefs({ default_session_mode: v });
              }}
              style={{ width: 130 }}
            >
              {MODES.map((m) => (
                <option key={m} value={m}>{m}</option>
              ))}
            </select>
            <select
              value={modelPref}
              onChange={(e) => {
                setModelPref(e.target.value);
                void savePrefs({ preferred_model_tier: e.target.value });
              }}
              style={{ width: 120 }}
              title="Model tier pref"
            >
              {TIERS.map((t) => (
                <option key={t} value={t}>model:{t}</option>
              ))}
            </select>
            <select
              value={thinking}
              onChange={(e) => {
                setThinking(e.target.value);
                void savePrefs({ thinking_level: e.target.value });
              }}
              style={{ width: 120 }}
              title="Thinking level"
            >
              {THINK.map((t) => (
                <option key={t} value={t}>think:{t}</option>
              ))}
            </select>
            <select value={agentId} onChange={(e) => setAgentId(e.target.value)} style={{ flex: 1 }}>
              {agentOptions.map((a) => (
                <option key={a.id || "auto"} value={a.id}>
                  {a.name}{a.id ? ` (${a.id})` : ""}
                </option>
              ))}
            </select>
          </div>
          <div className="stack" style={{ flex: 1, overflow: "auto", maxHeight: "50vh" }}>
            {messages.length === 0 && (
              <p className="muted">Диалог общий с Telegram/VS Code (continuum). Можно прикрепить файл.</p>
            )}
            {messages.map((m, i) => (
              <div
                key={i}
                className="panel"
                style={{
                  background:
                    m.role === "user"
                      ? "#0e1626"
                      : m.role === "trace"
                        ? "#101828"
                        : m.role === "suggest"
                          ? "#101828"
                          : "#13231f",
                  borderColor:
                    m.role === "trace"
                      ? "rgba(100,160,255,.35)"
                      : m.role === "suggest"
                        ? "rgba(100,200,120,.4)"
                        : undefined,
                }}
              >
                <div className="muted" style={{ fontSize: 12, marginBottom: 4 }}>
                  {m.role === "trace"
                    ? m.kind === "reasoning"
                      ? "💭 reasoning"
                      : "⚙️ tool"
                    : m.role === "suggest"
                      ? "mode hint"
                      : m.role}
                </div>
                <div style={{ whiteSpace: "pre-wrap", fontFamily: "var(--mono)", fontSize: m.role === "trace" ? 12 : 14 }}>
                  {m.content}
                </div>
                {m.role === "suggest" && m.suggestMode && (
                  <div className="row" style={{ marginTop: 8, gap: 8 }}>
                    <button
                      type="button"
                      onClick={() => {
                        const next = m.suggestMode as (typeof MODES)[number];
                        setMode(next);
                        void savePrefs({ default_session_mode: next });
                        if (m.resend) setInput(m.resend);
                      }}
                    >
                      Переключить в {m.suggestMode}
                    </button>
                  </div>
                )}
                {m.footer && (
                  <div className="muted" style={{ fontSize: 11, marginTop: 8 }}>{m.footer}</div>
                )}
              </div>
            ))}
          </div>
          {fileNote && (
            <pre className="muted" style={{ margin: 0, fontSize: 12, whiteSpace: "pre-wrap" }}>{fileNote}</pre>
          )}
          <form className="row" onSubmit={sendChat}>
            <label className="secondary" style={{ padding: "0.45rem 0.7rem", cursor: "pointer" }}>
              📎
              <input
                type="file"
                style={{ display: "none" }}
                onChange={(e) => void onFile(e.target.files?.[0] || null)}
              />
            </label>
            <input
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Message…"
              style={{ flex: 1 }}
            />
            <button type="submit">Send</button>
          </form>
          {error && <p style={{ color: "var(--danger)" }}>{error}</p>}
        </section>

        <aside className="stack">
          <div className="panel stack">
            <strong>Working Profile</strong>
            <textarea rows={5} value={profileNotes} onChange={(e) => setProfileNotes(e.target.value)} placeholder="How I work…" />
            <button type="button" onClick={() => void saveProfile()}>Save profile</button>
          </div>
          <div className="panel stack">
            <strong>Budget</strong>
            {usage ? (
              <p className="muted" style={{ margin: 0, fontSize: 13 }}>
                Day ${usage.daily_spend.toFixed(4)} / {usage.limits.daily_usd}
                <br />
                Month ${usage.monthly_spend.toFixed(4)} / {usage.limits.monthly_usd}
                <br />
                Hub ${usage.hub_monthly_spend.toFixed(4)} / {usage.limits.hub_monthly_usd}
              </p>
            ) : (
              <p className="muted">—</p>
            )}
            <div className="row">
              <button type="button" className="secondary" onClick={() => void exportUsage("csv")}>CSV</button>
              <button type="button" className="secondary" onClick={() => void exportUsage("json")}>JSON</button>
            </div>
          </div>
          <div className="panel stack">
            <strong>Telegram</strong>
            <p className="muted" style={{ margin: 0, fontSize: 13 }}>
              Бот: из <code>TELEGRAM_BOT_TOKEN</code> на сервере
              <br />
              1) Код → 2) <code>/link КОД</code>
            </p>
            <button type="button" onClick={() => void getTelegramLinkCode()}>
              Получить код привязки
            </button>
            {tgCode && (
              <div className="panel" style={{ background: "#0e1626", fontFamily: "var(--mono)", fontSize: 18 }}>
                <div className="muted" style={{ fontSize: 12 }}>код (~{tgHint})</div>
                <div style={{ userSelect: "all", letterSpacing: 1 }}>{tgCode}</div>
              </div>
            )}
          </div>
          {isAdmin && (
            <div className="panel stack">
              <strong>Users (owner/admin)</strong>
              <p className="muted" style={{ margin: 0, fontSize: 13 }}>
                Invite + link-код / выдача JWT. То же, что TG <code>/invite</code> · <code>/linkcode</code> · <code>/token</code>
              </p>
              <label className="stack">
                <span className="muted">Email</span>
                <input
                  value={adminEmail}
                  onChange={(e) => setAdminEmail(e.target.value)}
                  placeholder="user@example.com"
                />
              </label>
              <label className="stack">
                <span className="muted">Password (invite, optional)</span>
                <input
                  type="password"
                  value={adminPassword}
                  onChange={(e) => setAdminPassword(e.target.value)}
                  placeholder="auto if empty"
                />
              </label>
              <div className="row" style={{ flexWrap: "wrap" }}>
                <button type="button" onClick={() => void adminInvite()}>Invite</button>
                <button type="button" className="secondary" onClick={() => void adminLinkCode()}>
                  Link code
                </button>
                <button type="button" className="secondary" onClick={() => void adminIssueTokens()}>
                  Tokens
                </button>
              </div>
              {adminOut && (
                <pre
                  style={{
                    margin: 0,
                    fontSize: 11,
                    whiteSpace: "pre-wrap",
                    wordBreak: "break-all",
                    fontFamily: "var(--mono)",
                    userSelect: "all",
                  }}
                >
                  {adminOut}
                </pre>
              )}
            </div>
          )}
          {(me?.role === "owner" || me?.role === "admin" || me?.role === "member") && (
            <div className="panel stack">
              <strong>Operator Mode</strong>
              <p className="muted" style={{ margin: 0, fontSize: 13 }}>
                SSH/docker. Пароль из формы входа, TTL 60 мин.
              </p>
              <button type="button" className="secondary" onClick={() => void toggleOperator()}>
                {operatorOn ? "Disable" : "Enable"}
              </button>
            </div>
          )}
          <div className="panel stack">
            <strong>Баланс провайдеров</strong>
            <button type="button" className="secondary" onClick={() => void loadBalances()}>
              Обновить
            </button>
            {balances != null && (
              <pre style={{ margin: 0, fontSize: 11, whiteSpace: "pre-wrap", fontFamily: "var(--mono)" }}>
                {JSON.stringify(balances, null, 2)}
              </pre>
            )}
          </div>
        </aside>
      </div>
    </main>
  );
}
