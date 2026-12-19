"use client";

import Link from "next/link";
import { FormEvent, useEffect, useMemo, useState } from "react";
import AppShell from "../../components/AppShell";
import ContextBar from "../../components/ContextBar";
import LoginScreen from "../../components/LoginScreen";
import { ErrorPanel } from "../../components/ui";
import { Capabilities, fetchCapabilities } from "../../lib/capabilities";
import { api, getToken, setToken } from "../../lib/api";
import { t } from "../../lib/i18n";
import { useLocale } from "../../lib/useLocale";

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

export default function ChatPage() {
  const locale = useLocale();
  const [email, setEmail] = useState("owner@example.com");
  const [password, setPassword] = useState("");
  const [authed, setAuthed] = useState(false);
  const [caps, setCaps] = useState<Capabilities | null>(null);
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
  const [pendingFileIds, setPendingFileIds] = useState<string[]>([]);
  const [fileNote, setFileNote] = useState("");
  const [nodes, setNodes] = useState<Array<{ device_id?: string; device_name?: string }>>([]);
  const [localDeviceId, setLocalDeviceId] = useState("");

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
      try {
        setCaps(await fetchCapabilities());
      } catch {
        /* optional */
      }
      try {
        const mine = await api<{ devices?: Array<{ device_id?: string; device_name?: string }> }>(
          "/api/v1/devices/mine"
        );
        setNodes(mine.devices || []);
      } catch {
        setNodes([]);
      }
      if (typeof window !== "undefined") {
        const qid = new URLSearchParams(window.location.search).get("id");
        if (qid) await selectChat(qid);
      }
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
    setPendingFileIds([]);
    setFileNote("");
    setError("");
    try {
      const rows = await api<Array<{ role: string; content: string }>>(
        `/api/v1/conversations/${id}/messages`
      );
      setMessages(
        rows.map((r) => ({
          role: (r.role === "assistant" || r.role === "user" ? r.role : "assistant") as
            | "user"
            | "assistant",
          content: r.content,
        }))
      );
    } catch (err) {
      setMessages([]);
      setError(String(err));
    }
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
          ...(localDeviceId ? { local_device_id: localDeviceId } : {}),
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

  if (!authed) {
    return (
      <LoginScreen
        email={email}
        password={password}
        error={error}
        onEmail={setEmail}
        onPassword={setPassword}
        onSubmit={onAuth}
        extra={t("login_hint", locale)}
      />
    );
  }

  return (
    <AppShell
      title={t("chat_title", locale)}
      subtitle={`${me?.email || ""} · ${mode}${operatorOn ? " · Operator" : ""}`}
      actions={
        <div className="row">
          <span className="pill">model: {modelPref}</span>
          <span className="pill">tier: {tier}</span>
          {usage && (
            <span className="pill">
              ${usage.daily_spend.toFixed(4)} / ${usage.limits.daily_usd}
            </span>
          )}
          <button
            className="secondary"
            type="button"
            onClick={() => {
              setToken(null);
              setAuthed(false);
            }}
          >
            {t("sign_out", locale)}
          </button>
        </div>
      }
    >
      <ContextBar
        caps={caps}
        usage={
          usage
            ? {
                daily_spend: usage.daily_spend,
                daily_limit: usage.limits.daily_usd,
                model: modelPref,
                tools: agentId || "auto-route",
              }
            : { model: modelPref }
        }
      />
      {error && <ErrorPanel error={error} onRetry={() => setError("")} />}
      <div className="chat-layout">
        <aside className="panel stack chat-list" aria-label="Conversations">
          <div className="row" style={{ justifyContent: "space-between" }}>
            <strong>{t("chat_title", locale)}</strong>
            <button type="button" className="secondary" onClick={() => void newChat()} aria-label={t("new_chat", locale)}>+</button>
          </div>
          {chats.length === 0 && <p className="muted" style={{ fontSize: 13 }}>{t("no_chats", locale)}</p>}
          {chats.map((c) => (
            <div key={c.id} className="chat-item-row">
              <button
                type="button"
                className={`chat-item${conversationId === c.id ? " active" : ""}`}
                onClick={() => void selectChat(c.id)}
              >
                <div>{c.title || c.id.slice(0, 8)}</div>
                <div className="muted" style={{ fontSize: 11 }}>{c.session_mode} · {c.model_tier}</div>
              </button>
              <button
                type="button"
                className="ghost"
                onClick={() => void deleteChat(c.id)}
              >
                ×
              </button>
            </div>
          ))}
        </aside>

        <section className="panel chat-thread">
          <div className="chat-toolbar">
            <select
              value={mode}
              onChange={(e) => {
                const v = e.target.value as (typeof MODES)[number];
                setMode(v);
                void savePrefs({ default_session_mode: v });
              }}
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
              title="Model tier pref"
            >
              {TIERS.map((tierName) => (
                <option key={tierName} value={tierName}>model:{tierName}</option>
              ))}
            </select>
            <select
              value={localDeviceId}
              onChange={(e) => setLocalDeviceId(e.target.value)}
              title="Paired Local Runtime node"
            >
              <option value="">node: hub</option>
              {nodes.map((n) => (
                <option key={n.device_id} value={n.device_id || ""}>
                  node:{n.device_name || n.device_id}
                </option>
              ))}
            </select>
            <select
              value={thinking}
              onChange={(e) => {
                setThinking(e.target.value);
                void savePrefs({ thinking_level: e.target.value });
              }}
              title="Thinking level"
            >
              {THINK.map((level) => (
                <option key={level} value={level}>think:{level}</option>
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
          <div className="chat-messages">
            {messages.length === 0 && (
              <p className="muted">{t("chat_empty", locale)}</p>
            )}
            {messages.map((m, i) => (
              <div
                key={i}
                className={`msg ${
                  m.role === "user"
                    ? "msg-user"
                    : m.role === "trace"
                      ? "msg-trace"
                      : m.role === "suggest"
                        ? "msg-suggest"
                        : "msg-assistant"
                }`}
              >
                <div className="msg-role">
                  {m.role === "trace"
                    ? m.kind === "reasoning"
                      ? "reasoning"
                      : "tool"
                    : m.role === "suggest"
                      ? "mode hint"
                      : m.role}
                </div>
                <div className="msg-body">{m.content}</div>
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
                      Switch to {m.suggestMode}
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
          <form className="composer" onSubmit={sendChat}>
            <label className="attach-btn" aria-label="Attach file">
              +
              <input
                type="file"
                style={{ display: "none" }}
                onChange={(e) => void onFile(e.target.files?.[0] || null)}
              />
            </label>
            <input
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder={t("message_placeholder", locale)}
            />
            <button type="submit">{t("send", locale)}</button>
          </form>
          {error && <p style={{ color: "var(--danger)" }}>{error}</p>}
        </section>

        <aside className="stack chat-side">
          <div className="panel stack">
            <strong>{t("working_profile", locale)}</strong>
            <textarea rows={5} value={profileNotes} onChange={(e) => setProfileNotes(e.target.value)} placeholder="How I work…" />
            <button type="button" onClick={() => void saveProfile()}>{t("save_profile", locale)}</button>
          </div>
          <div className="panel stack">
            <strong>{t("budget", locale)}</strong>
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
            <strong>{t("workspace", locale)}</strong>
            <p className="muted" style={{ margin: 0, fontSize: 13 }}>
              Modes: Ask (Q&A) · Plan (outline) · Agent (tools) · Debug · Multitask
            </p>
            <Link href="/settings">{t("settings_link", locale)} →</Link>
            <Link href="/models">{t("models_providers", locale)} →</Link>
            <Link href="/tasks">{t("tasks_link", locale)} →</Link>
          </div>
          {operatorOn && (
            <div className="panel stack">
              <strong className="operator">Operator on</strong>
              <button type="button" className="secondary" onClick={() => void toggleOperator()}>
                Disable
              </button>
            </div>
          )}
        </aside>
      </div>
    </AppShell>
  );
}
