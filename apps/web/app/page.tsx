"use client";

import { FormEvent, useEffect, useMemo, useState } from "react";
import { api, getToken, setToken } from "../lib/api";

type Agent = { id: string; name: string; goal: string; model_tier: string; category: string };
type ChatMsg = { role: "user" | "assistant"; content: string };
type Usage = {
  daily_spend: number;
  monthly_spend: number;
  hub_monthly_spend: number;
  limits: { daily_usd: number; monthly_usd: number; hub_monthly_usd: number };
};

const MODES = ["ask", "plan", "agent", "debug", "multitask"] as const;

export default function HomePage() {
  const [email, setEmail] = useState("owner@example.com");
  const [password, setPassword] = useState("changeme123");
  const [authed, setAuthed] = useState(false);
  const [me, setMe] = useState<{ email: string; role: string; operator_mode_enabled: boolean } | null>(null);
  const [agents, setAgents] = useState<Agent[]>([]);
  const [mode, setMode] = useState<(typeof MODES)[number]>("ask");
  const [agentId, setAgentId] = useState<string>("");
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [input, setInput] = useState("");
  const [messages, setMessages] = useState<ChatMsg[]>([]);
  const [usage, setUsage] = useState<Usage | null>(null);
  const [tier, setTier] = useState("nano");
  const [error, setError] = useState("");
  const [profileNotes, setProfileNotes] = useState("");
  const [operatorOn, setOperatorOn] = useState(false);
  const [tgCode, setTgCode] = useState<string | null>(null);
  const [tgHint, setTgHint] = useState("");
  const [balances, setBalances] = useState<unknown>(null);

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
      const user = await api<{ email: string; role: string; operator_mode_enabled: boolean }>("/api/v1/me");
      setMe(user);
      setOperatorOn(user.operator_mode_enabled);
      const list = await api<Agent[]>("/api/v1/agents");
      setAgents(list);
      const u = await api<Usage>("/api/v1/usage/summary");
      setUsage(u);
      const profile = await api<{ notes: string }>("/api/v1/profile");
      setProfileNotes(profile.notes || "");
    } catch (e) {
      setAuthed(false);
      setToken(null);
      setError(String(e));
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

  async function sendChat(e: FormEvent) {
    e.preventDefault();
    if (!input.trim()) return;
    const text = input.trim();
    setInput("");
    setMessages((m) => [...m, { role: "user", content: text }]);
    try {
      const res = await api<{
        conversation_id: string;
        reply: string;
        tier: string;
        agent_id: string | null;
      }>("/api/v1/chat", {
        method: "POST",
        json: {
          conversation_id: conversationId,
          message: text,
          session_mode: mode,
          agent_id: agentId || null,
          channel: "web",
          auto_route: !agentId,
        },
      });
      setConversationId(res.conversation_id);
      setTier(res.tier);
      setMessages((m) => [...m, { role: "assistant", content: res.reply }]);
      const u = await api<Usage>("/api/v1/usage/summary");
      setUsage(u);
    } catch (err) {
      setError(String(err));
    }
  }

  async function saveProfile() {
    await api("/api/v1/profile", {
      method: "PUT",
      json: { notes: profileNotes, default_session_mode: mode },
    });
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
    <main style={{ maxWidth: 1100, margin: "0 auto", padding: "1.25rem" }}>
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

      <div style={{ display: "grid", gridTemplateColumns: "1fr 280px", gap: "1rem" }}>
        <section className="panel stack" style={{ minHeight: "70vh" }}>
          <div className="row">
            <select value={mode} onChange={(e) => setMode(e.target.value as (typeof MODES)[number])} style={{ width: 160 }}>
              {MODES.map((m) => (
                <option key={m} value={m}>{m}</option>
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
          <div className="stack" style={{ flex: 1, overflow: "auto", maxHeight: "55vh" }}>
            {messages.length === 0 && <p className="muted">Start a dialogue. Working Profile and mode apply automatically.</p>}
            {messages.map((m, i) => (
              <div key={i} className="panel" style={{ background: m.role === "user" ? "#0e1626" : "#13231f" }}>
                <div className="muted" style={{ fontSize: 12, marginBottom: 4 }}>{m.role}</div>
                <div style={{ whiteSpace: "pre-wrap", fontFamily: "var(--mono)", fontSize: 14 }}>{m.content}</div>
              </div>
            ))}
          </div>
          <form className="row" onSubmit={sendChat}>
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
              Бот: <code>@YOUR_HUB_BOT</code>
              <br />
              1) Нажмите кнопку → получите код
              <br />
              2) В боте: <code>/link КОД</code>
            </p>
            <button type="button" onClick={() => void getTelegramLinkCode()}>
              Получить код привязки
            </button>
            {tgCode && (
              <div
                className="panel"
                style={{ background: "#0e1626", fontFamily: "var(--mono)", fontSize: 18 }}
              >
                <div className="muted" style={{ fontSize: 12 }}>код (~{tgHint})</div>
                <div style={{ userSelect: "all", letterSpacing: 1 }}>{tgCode}</div>
                <div className="muted" style={{ fontSize: 12, marginTop: 8 }}>
                  Отправьте боту: /link {tgCode}
                </div>
              </div>
            )}
          </div>
          {(me?.role === "owner" || me?.role === "admin" || me?.role === "member") && (
            <div className="panel stack">
              <strong>Operator Mode</strong>
              <p className="muted" style={{ margin: 0, fontSize: 13 }}>
                Включите перед SSH/docker с Telegram или Web. Пароль из формы входа, TTL 60 мин.
                Не вставляйте пароли серверов в чат — ключи на Hub.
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
