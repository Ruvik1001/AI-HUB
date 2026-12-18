"use client";

import Link from "next/link";
import { FormEvent, useEffect, useState } from "react";
import AppShell, { StatusBadge } from "../components/AppShell";
import ContextBar from "../components/ContextBar";
import { ErrorPanel, LoadingState } from "../components/ui";
import { needsSetup } from "../lib/capabilities";
import { api, getToken, setToken } from "../lib/api";
import { t } from "../lib/i18n";

type Dash = {
  hub_id: string;
  usage: {
    daily_spend: number;
    monthly_spend: number;
    hub_monthly_spend: number;
    limits: { daily_usd: number; monthly_usd: number; hub_monthly_usd: number };
  };
  hub_health: { redis: string; status: string };
  projects: Array<{ id: string; name: string; mode: string; indexed?: boolean; index_status?: string }>;
  conversations: Array<{ id: string; title: string; session_mode: string }>;
  active_tasks: Array<{ id: string; title: string; status: string }>;
  waiting_confirmation: Array<{ id: string; title: string; status: string }>;
  recent_completed: Array<{ id: string; title: string; status: string }>;
};

type Caps = {
  version: string;
  features: Record<string, { status: string; label: string; detail?: string }>;
  runtime: { redis: string; sandbox_enabled: boolean };
};

export default function HomePage() {
  const [email, setEmail] = useState("owner@example.com");
  const [password, setPassword] = useState("");
  const [authed, setAuthed] = useState(false);
  const [me, setMe] = useState<{ email: string; role: string } | null>(null);
  const [dash, setDash] = useState<Dash | null>(null);
  const [caps, setCaps] = useState<Caps | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (getToken()) {
      setAuthed(true);
      void load();
    } else {
      setLoading(false);
    }
  }, []);

  async function load() {
    setLoading(true);
    setError("");
    try {
      const user = await api<{ email: string; role: string }>("/api/v1/me");
      setMe(user);
      const [d, c] = await Promise.all([
        api<Dash>("/api/v1/product/dashboard"),
        api<Caps>("/api/v1/product/capabilities"),
      ]);
      setDash(d);
      setCaps(c);
    } catch (e) {
      setAuthed(false);
      setToken(null);
      setError(String(e));
    } finally {
      setLoading(false);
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
      await load();
    } catch (err) {
      setError(String(err));
    }
  }

  if (!authed) {
    return (
      <main style={{ maxWidth: 480, margin: "10vh auto", padding: "1rem" }}>
        <h1 style={{ fontSize: "2rem", marginBottom: "0.25rem" }}>AI Hub Factory</h1>
        <p className="muted">Self-hosted AI workspace for teams</p>
        <form className="panel stack" style={{ marginTop: "1.5rem" }} onSubmit={(e) => onAuth(e, "login")}>
          <label className="stack" htmlFor="login-email">
            <span className="muted">Email</span>
            <input id="login-email" name="email" autoComplete="username" value={email} onChange={(e) => setEmail(e.target.value)} />
          </label>
          <label className="stack" htmlFor="login-password">
            <span className="muted">Password</span>
            <input id="login-password" name="password" type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} />
          </label>
          {error && <p style={{ color: "var(--danger)" }}>{error}</p>}
          <div className="row">
            <button type="submit">{t("sign_in")}</button>
            <button type="button" className="secondary" onClick={(e) => onAuth(e as unknown as FormEvent, "register")}>
              {t("register")}
            </button>
          </div>
          <p className="muted" style={{ margin: 0, fontSize: 13 }}>
            New instance? After sign-in, open <strong>Setup</strong> for the operator checklist.
          </p>
        </form>
      </main>
    );
  }

  const healthOk = dash?.hub_health?.status === "ok";

  return (
    <AppShell
      title="Home"
      subtitle={`${me?.email || ""} · hub ${dash?.hub_id || "…"}`}
      actions={
        <div className="row">
          <span className="pill">
            <span className={`status-dot ${healthOk ? "ok" : "warn"}`} />{" "}
            Hub {dash?.hub_health?.status || "…"}
          </span>
          <Link className="nav-link" href="/setup" style={{ border: "1px solid var(--line)" }}>
            {t("nav_setup")}
          </Link>
          <Link className="nav-link" href="/chat" style={{ border: "1px solid var(--line)" }}>
            {t("nav_chat")}
          </Link>
          <button
            className="secondary"
            type="button"
            onClick={() => {
              setToken(null);
              setAuthed(false);
            }}
          >
            {t("sign_out")}
          </button>
        </div>
      }
    >
      {loading && <LoadingState />}
      {error && <ErrorPanel error={error} onRetry={() => void load()} />}

      {caps && (
        <ContextBar
          caps={caps}
          usage={
            dash
              ? {
                  daily_spend: dash.usage.daily_spend,
                  daily_limit: dash.usage.limits.daily_usd,
                }
              : null
          }
        />
      )}

      {needsSetup(caps) && (
        <div className="panel stack" style={{ marginBottom: "1rem" }} role="status">
          <strong>Configuration required</strong>
          <p className="muted" style={{ margin: 0, fontSize: 13 }}>
            Chat/models need a provider (or lab <code>LLM_MOCK=1</code>). Use the Setup wizard — do not treat missing
            keys as a green product.
          </p>
          <Link href="/setup" className="nav-link" style={{ border: "1px solid var(--line)", width: "fit-content" }}>
            Open Setup →
          </Link>
        </div>
      )}

      {dash && (
        <div className="stack" style={{ gap: "1rem" }}>
          <section className="grid-cards">
            <div className="panel stack">
              <strong>Spend today</strong>
              <div style={{ fontSize: "1.4rem", fontWeight: 700 }}>
                ${dash.usage.daily_spend.toFixed(4)}
              </div>
              <span className="muted">limit ${dash.usage.limits.daily_usd}</span>
            </div>
            <div className="panel stack">
              <strong>Spend month</strong>
              <div style={{ fontSize: "1.4rem", fontWeight: 700 }}>
                ${dash.usage.monthly_spend.toFixed(4)}
              </div>
              <span className="muted">hub ${dash.usage.hub_monthly_spend.toFixed(4)}</span>
            </div>
            <div className="panel stack">
              <strong>Redis</strong>
              <div className="row">
                <span className={`status-dot ${dash.hub_health.redis === "ok" ? "ok" : "err"}`} />
                {dash.hub_health.redis}
              </div>
              <span className="muted">Queue / approvals durability</span>
            </div>
            <div className="panel stack">
              <strong>Needs you</strong>
              <div style={{ fontSize: "1.4rem", fontWeight: 700 }}>
                {dash.waiting_confirmation.length}
              </div>
              <Link href="/tasks">Review confirmations →</Link>
            </div>
          </section>

          <section className="grid-cards">
            <div className="panel stack">
              <div className="row" style={{ justifyContent: "space-between" }}>
                <strong>Active tasks</strong>
                <Link href="/tasks">All</Link>
              </div>
              {dash.active_tasks.length === 0 && <p className="empty">No active tasks</p>}
              {dash.active_tasks.map((t) => (
                <Link key={t.id} href={`/tasks?id=${t.id}`} className="muted" style={{ textDecoration: "none" }}>
                  {t.title} · {t.status}
                </Link>
              ))}
            </div>
            <div className="panel stack">
              <div className="row" style={{ justifyContent: "space-between" }}>
                <strong>Recent chats</strong>
                <Link href="/chat">Chat</Link>
              </div>
              {dash.conversations.length === 0 && <p className="empty">Start a conversation</p>}
              {dash.conversations.map((c) => (
                <Link
                  key={c.id}
                  href={`/chat?id=${c.id}`}
                  className="muted"
                  style={{ fontSize: 13, textDecoration: "none" }}
                >
                  {c.title || c.id.slice(0, 8)} · {c.session_mode}
                </Link>
              ))}
            </div>
            <div className="panel stack">
              <div className="row" style={{ justifyContent: "space-between" }}>
                <strong>Projects</strong>
                <Link href="/projects">Manage</Link>
              </div>
              {dash.projects.length === 0 && <p className="empty">No projects yet</p>}
              {dash.projects.map((p) => (
                <div key={p.id} className="muted" style={{ fontSize: 13 }}>
                  {p.name} · {p.mode}
                  {p.index_status ? ` · ${p.index_status}` : ""}
                </div>
              ))}
            </div>
            <div className="panel stack">
              <strong>Completed</strong>
              {dash.recent_completed.length === 0 && <p className="empty">—</p>}
              {dash.recent_completed.map((t) => (
                <div key={t.id} className="muted" style={{ fontSize: 13 }}>
                  {t.title}
                </div>
              ))}
            </div>
          </section>

          {caps && (
            <section className="panel stack">
              <div className="row" style={{ justifyContent: "space-between" }}>
                <strong>Capability status</strong>
                <span className="muted">{caps.version}</span>
              </div>
              <div className="row" style={{ gap: "0.5rem" }}>
                {Object.values(caps.features).map((f) => (
                  <span key={f.label} className="pill" title={f.detail || ""}>
                    {f.label} <StatusBadge status={f.status} />
                  </span>
                ))}
              </div>
              <p className="muted" style={{ margin: 0, fontSize: 13 }}>
                Experimental features are visible but not GA for pilot trust.
              </p>
            </section>
          )}
        </div>
      )}
    </AppShell>
  );
}
