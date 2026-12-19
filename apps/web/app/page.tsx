"use client";

import Link from "next/link";
import { FormEvent, useEffect, useState } from "react";
import AppShell, { StatusBadge } from "../components/AppShell";
import ContextBar from "../components/ContextBar";
import LoginScreen from "../components/LoginScreen";
import { ErrorPanel, LoadingState } from "../components/ui";
import { needsSetup } from "../lib/capabilities";
import { api, getToken, setToken } from "../lib/api";
import { t } from "../lib/i18n";
import { useLocale } from "../lib/useLocale";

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
  const locale = useLocale();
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
      <LoginScreen
        email={email}
        password={password}
        error={error}
        onEmail={setEmail}
        onPassword={setPassword}
        onSubmit={onAuth}
      />
    );
  }

  const healthOk = dash?.hub_health?.status === "ok";

  return (
    <AppShell
      title={t("home_title", locale)}
      subtitle={`${me?.email || ""} · hub ${dash?.hub_id || "…"}`}
      actions={
        <div className="row">
          <span className="pill">
            <span className={`status-dot ${healthOk ? "ok" : "warn"}`} />{" "}
            Hub {dash?.hub_health?.status || "…"}
          </span>
          <Link className="nav-link" href="/setup" style={{ border: "1px solid var(--line)" }}>
            {t("nav_setup", locale)}
          </Link>
          <Link className="nav-link" href="/chat" style={{ border: "1px solid var(--line)" }}>
            {t("nav_chat", locale)}
          </Link>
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

      {caps && needsSetup(caps) && (
        <div className="panel stack" style={{ marginBottom: "1rem" }} role="status">
          <strong>{t("config_required", locale)}</strong>
          <p className="muted" style={{ margin: 0, fontSize: 13 }}>
            {t("config_required_body", locale)}
          </p>
          <Link href="/setup" className="nav-link" style={{ border: "1px solid var(--line)", width: "fit-content" }}>
            {t("open_setup", locale)} →
          </Link>
        </div>
      )}

      {dash && (
        <div className="stack" style={{ gap: "1rem" }}>
          <section className="launch-row">
            <Link className="launch-card" href="/chat">
              <strong>{t("launch_chat", locale)}</strong>
              <span className="muted">{t("chat_empty", locale)}</span>
            </Link>
            <Link className="launch-card" href="/tasks">
              <strong>{t("launch_tasks", locale)}</strong>
              <span className="muted">{t("chat_vs_task", locale)}</span>
            </Link>
            <Link className="launch-card" href="/models">
              <strong>{t("launch_models", locale)}</strong>
              <span className="muted">{t("models_providers", locale)}</span>
            </Link>
          </section>

          <section className="grid-cards">
            <div className="panel stack">
              <strong>{t("spend_today", locale)}</strong>
              <div className="stat-value">
                ${dash.usage.daily_spend.toFixed(4)}
              </div>
              <span className="muted">limit ${dash.usage.limits.daily_usd}</span>
            </div>
            <div className="panel stack">
              <strong>{t("spend_month", locale)}</strong>
              <div className="stat-value">
                ${dash.usage.monthly_spend.toFixed(4)}
              </div>
              <span className="muted">hub ${dash.usage.hub_monthly_spend.toFixed(4)}</span>
            </div>
            <div className="panel stack">
              <strong>{t("redis", locale)}</strong>
              <div className="row">
                <span className={`status-dot ${dash.hub_health.redis === "ok" ? "ok" : "err"}`} />
                {dash.hub_health.redis}
              </div>
              <span className="muted">{t("redis_hint", locale)}</span>
            </div>
            <div className="panel stack">
              <strong>{t("needs_you", locale)}</strong>
              <div className="stat-value">
                {dash.waiting_confirmation.length}
              </div>
              <Link href="/tasks">{t("review_confirmations", locale)} →</Link>
            </div>
          </section>

          <section className="grid-cards">
            <div className="panel stack">
              <div className="row" style={{ justifyContent: "space-between" }}>
                <strong>{t("active_tasks", locale)}</strong>
                <Link href="/tasks">{t("all", locale)}</Link>
              </div>
              {dash.active_tasks.length === 0 && <p className="empty">{t("no_active_tasks", locale)}</p>}
              {dash.active_tasks.map((task) => (
                <Link key={task.id} href={`/tasks?id=${task.id}`} className="muted" style={{ textDecoration: "none" }}>
                  {task.title} · {task.status}
                </Link>
              ))}
            </div>
            <div className="panel stack">
              <div className="row" style={{ justifyContent: "space-between" }}>
                <strong>{t("recent_chats", locale)}</strong>
                <Link href="/chat">{t("nav_chat", locale)}</Link>
              </div>
              {dash.conversations.length === 0 && <p className="empty">{t("start_conversation", locale)}</p>}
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
                <strong>{t("projects", locale)}</strong>
                <Link href="/projects">{t("manage", locale)}</Link>
              </div>
              {dash.projects.length === 0 && <p className="empty">{t("no_projects", locale)}</p>}
              {dash.projects.map((p) => (
                <div key={p.id} className="muted" style={{ fontSize: 13 }}>
                  {p.name} · {p.mode}
                  {p.index_status ? ` · ${p.index_status}` : ""}
                </div>
              ))}
            </div>
            <div className="panel stack">
              <strong>{t("completed", locale)}</strong>
              {dash.recent_completed.length === 0 && <p className="empty">—</p>}
              {dash.recent_completed.map((task) => (
                <div key={task.id} className="muted" style={{ fontSize: 13 }}>
                  {task.title}
                </div>
              ))}
            </div>
          </section>

          {caps && (
            <section className="panel stack">
              <div className="row" style={{ justifyContent: "space-between" }}>
                <strong>{t("capability_status", locale)}</strong>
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
                {t("experimental_note", locale)}
              </p>
            </section>
          )}
        </div>
      )}
    </AppShell>
  );
}
