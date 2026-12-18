"use client";

import Link from "next/link";
import { FormEvent, useCallback, useEffect, useState } from "react";
import AppShell, { StatusBadge } from "../../components/AppShell";
import { AuthRequired, EmptyState, ErrorPanel, LoadingState } from "../../components/ui";
import { Capabilities, fetchCapabilities, needsSetup } from "../../lib/capabilities";
import { api, getToken } from "../../lib/api";
import { t } from "../../lib/i18n";

type StepId =
  | "admin"
  | "hub"
  | "provider"
  | "model_test"
  | "budgets"
  | "storage"
  | "integrations"
  | "backup"
  | "security";

type Step = {
  id: StepId;
  title: string;
  titleRu: string;
  done: boolean;
  blocked?: boolean;
  detail: string;
  actionHref?: string;
  actionLabel?: string;
};

type Card = { id: string; title: string; env_key: string; why: string };

export default function SetupPage() {
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<unknown>(null);
  const [caps, setCaps] = useState<Capabilities | null>(null);
  const [me, setMe] = useState<{ email: string; role: string } | null>(null);
  const [health, setHealth] = useState<Record<string, unknown> | null>(null);
  const [cards, setCards] = useState<Card[]>([]);
  const [secretProvider, setSecretProvider] = useState("openrouter");
  const [secretValue, setSecretValue] = useState("");
  const [secretResult, setSecretResult] = useState<string | null>(null);
  const [checklistDone, setChecklistDone] = useState<Record<string, boolean>>({});

  const load = useCallback(async () => {
    if (!getToken()) {
      setLoading(false);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const [user, c, cardsRes] = await Promise.all([
        api<{ email: string; role: string }>("/api/v1/me"),
        fetchCapabilities(),
        api<Card[]>("/api/v1/secrets/cards").catch(() => [] as Card[]),
      ]);
      setMe(user);
      setCaps(c);
      setCards(cardsRes);
      const h = await fetch("/health").then((r) => r.json()).catch(() => null);
      setHealth(h);
      const saved = localStorage.getItem("aihub_setup_checks");
      if (saved) setChecklistDone(JSON.parse(saved));
    } catch (e) {
      setError(e);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  function mark(id: string, value = true) {
    const next = { ...checklistDone, [id]: value };
    setChecklistDone(next);
    localStorage.setItem("aihub_setup_checks", JSON.stringify(next));
  }

  async function onFormatCheck(e: FormEvent) {
    e.preventDefault();
    setSecretResult(null);
    try {
      const res = await api<{ ok: boolean; last4: string; message: string }>("/api/v1/secrets/test", {
        method: "POST",
        json: { provider: secretProvider, value: secretValue },
      });
      // Honest: API is a format stub — never claim live connect
      setSecretResult(
        res.ok
          ? `Format check OK (…${res.last4}). This does NOT persist the key or prove live provider connectivity — set ${secretProvider.toUpperCase()} env / secrets.env on the host, then re-check Models.`
          : `Format check failed: ${res.message}`
      );
      if (res.ok) mark("provider_format");
    } catch (err) {
      setSecretResult(String(err));
    }
  }

  if (!getToken()) {
    return (
      <AppShell title={t("setup_title")} subtitle={t("setup_subtitle")}>
        <AuthRequired />
      </AppShell>
    );
  }

  const redis = caps?.runtime?.redis || (health as { checks?: { redis?: string } } | null)?.checks?.redis;
  const steps: Step[] = [
    {
      id: "admin",
      title: "Admin account",
      titleRu: "Учётная запись админа",
      done: !!me,
      detail: me ? `Signed in as ${me.email} (${me.role})` : "Sign in or register on Home",
      actionHref: "/",
      actionLabel: "Home",
    },
    {
      id: "hub",
      title: "Instance / hub",
      titleRu: "Инстанс / hub",
      done: !!(health && (health as { status?: string }).status),
      detail: health
        ? `Health ${(health as { status?: string }).status}; hub ${(health as { hub_id?: string }).hub_id || "—"}`
        : "Waiting for /health",
    },
    {
      id: "provider",
      title: "Provider setup",
      titleRu: "Провайдер",
      done: (caps?.runtime?.providers_configured || 0) > 0 || !!caps?.llm_mock || !!checklistDone.provider_format,
      detail: caps?.features?.models?.detail || "Configure provider keys via host env (not stored from this stub form)",
      actionHref: "/models",
      actionLabel: "Models",
    },
    {
      id: "model_test",
      title: "Model capability test",
      titleRu: "Проверка модели",
      done: caps?.features?.chat?.status === "ready" || !!checklistDone.model_chat,
      detail:
        caps?.features?.chat?.status === "ready"
          ? "Chat capability ready — send a ping in Chat"
          : "Chat is config_required until a provider or LLM_MOCK=1 is available",
      actionHref: "/chat",
      actionLabel: "Open Chat",
    },
    {
      id: "budgets",
      title: "Budgets",
      titleRu: "Бюджеты",
      done: caps?.features?.usage?.status === "ready" || !!checklistDone.budgets,
      detail: "Usage & hard stops are enforced server-side. Review limits on Usage.",
      actionHref: "/usage",
      actionLabel: "Usage",
    },
    {
      id: "storage",
      title: "Storage / queue",
      titleRu: "Хранилище / очередь",
      done: redis === "ok" || !!checklistDone.storage,
      detail:
        redis === "ok"
          ? "Redis reachable"
          : "Redis unavailable — Tasks degraded; start Redis + worker for durable jobs",
      actionHref: "/tasks",
      actionLabel: "Tasks",
    },
    {
      id: "integrations",
      title: "Integrations",
      titleRu: "Интеграции",
      done: !!checklistDone.integrations,
      detail: caps?.features?.integrations?.detail || "Optional; OAuth connect UI is limited — see Integrations page",
      actionHref: "/integrations",
      actionLabel: "Integrations",
    },
    {
      id: "backup",
      title: "Backup checklist",
      titleRu: "Резервное копирование",
      done: !!checklistDone.backup,
      detail: caps?.features?.backup_restore?.detail || "Run deploy backup scripts; restore drill may be NOT RUN",
    },
    {
      id: "security",
      title: "Security checklist",
      titleRu: "Безопасность",
      done: !!checklistDone.security,
      detail: "Review users/roles, MCP grants, sandbox profile, operator mode under Settings + Tools",
      actionHref: "/settings",
      actionLabel: "Settings",
    },
  ];

  const openCount = steps.filter((s) => !s.done).length;

  return (
    <AppShell
      title={t("setup_title")}
      subtitle={t("setup_subtitle")}
      actions={
        <div className="row">
          {needsSetup(caps) && <StatusBadge status="config_required" />}
          <button type="button" className="secondary" onClick={() => void load()}>
            Refresh
          </button>
        </div>
      }
    >
      {loading && <LoadingState />}
      {error != null && <ErrorPanel error={error} onRetry={() => void load()} />}

      {!loading && (
        <div className="stack" style={{ gap: "1rem" }}>
          <section className="panel stack">
            <strong>
              {openCount === 0 ? "Setup checklist complete (operator-marked + runtime)" : `${openCount} step(s) still open`}
            </strong>
            <p className="muted" style={{ margin: 0, fontSize: 13 }}>
              Runtime statuses come from <code>/api/v1/product/capabilities</code>. Manual checks are stored in this browser only.
              Provider paste below is a <strong>format check stub</strong> — keys are not persisted by the API.
            </p>
          </section>

          <ol className="setup-steps stack" style={{ listStyle: "none", padding: 0, margin: 0 }}>
            {steps.map((s, i) => (
              <li key={s.id} className="panel stack">
                <div className="row" style={{ justifyContent: "space-between" }}>
                  <strong>
                    {i + 1}. {s.title}
                  </strong>
                  <StatusBadge status={s.done ? "ready" : "config_required"} />
                </div>
                <p className="muted" style={{ margin: 0, fontSize: 13 }}>
                  {s.detail}
                </p>
                <div className="row">
                  {s.actionHref && (
                    <Link href={s.actionHref} className="nav-link" style={{ border: "1px solid var(--line)" }}>
                      {s.actionLabel || "Open"}
                    </Link>
                  )}
                  {!s.done && (
                    <button type="button" className="secondary" onClick={() => mark(s.id)}>
                      Mark reviewed
                    </button>
                  )}
                  {s.done && checklistDone[s.id] && (
                    <button type="button" className="secondary" onClick={() => mark(s.id, false)}>
                      Unmark
                    </button>
                  )}
                </div>
              </li>
            ))}
          </ol>

          <section className="panel stack">
            <strong>Provider key format check (admin)</strong>
            <p className="muted" style={{ margin: 0, fontSize: 13 }}>
              Does <em>not</em> write secrets. Set env on the host after a successful format check, then verify Models / Chat.
            </p>
            {cards.length === 0 ? (
              <EmptyState title="No secret cards" hint="Owner/admin role required, or API unavailable." />
            ) : (
              <form className="stack" onSubmit={onFormatCheck}>
                <label className="stack">
                  <span className="muted">Provider card</span>
                  <select value={secretProvider} onChange={(e) => setSecretProvider(e.target.value)}>
                    {cards.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.title} ({c.env_key})
                      </option>
                    ))}
                  </select>
                </label>
                <label className="stack">
                  <span className="muted">Paste value (not stored)</span>
                  <input
                    type="password"
                    autoComplete="off"
                    value={secretValue}
                    onChange={(e) => setSecretValue(e.target.value)}
                    placeholder="sk-…"
                  />
                </label>
                <button type="submit">Run format check</button>
              </form>
            )}
            {secretResult && (
              <p role="status" style={{ color: secretResult.includes("NOT") ? "var(--warn)" : "var(--muted)", fontSize: 13 }}>
                {secretResult}
              </p>
            )}
          </section>

          <section className="panel stack">
            <strong>Docs for operators</strong>
            <p className="muted" style={{ margin: 0, fontSize: 13 }}>
              After checklist: install via deploy scripts, set secrets.env, run migrations, start API + Redis + worker + web.
              See <code>docs/operations/</code> and <code>docs/features.md</code> for honest capability claims.
            </p>
            <Link href="/" className="nav-link" style={{ border: "1px solid var(--line)", width: "fit-content" }}>
              Back to Home
            </Link>
          </section>
        </div>
      )}
    </AppShell>
  );
}
