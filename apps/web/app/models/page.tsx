"use client";

import { useEffect, useState } from "react";
import AppShell, { StatusBadge } from "../../components/AppShell";
import { api, getToken } from "../../lib/api";

type Provider = {
  id: string;
  name: string;
  openai_compatible?: boolean;
  supports_tools?: boolean;
  privacy_local?: boolean;
  circuit_open?: boolean;
};

type Card = {
  id: string;
  title: string;
  why: string;
  steps: string[];
  env_key: string;
};

export default function ModelsPage() {
  const [providers, setProviders] = useState<Provider[]>([]);
  const [cards, setCards] = useState<Card[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [capsDetail, setCapsDetail] = useState("");

  useEffect(() => {
    if (!getToken()) {
      setError("Sign in from Home first");
      return;
    }
    Promise.all([
      api<Provider[]>("/api/v1/providers"),
      api<{ features: { models: { status: string; detail?: string } } }>("/api/v1/product/capabilities"),
      api<Card[]>("/api/v1/secrets/cards").catch(() => [] as Card[]),
    ])
      .then(([p, caps, c]) => {
        setProviders(p);
        setCapsDetail(caps.features.models.detail || caps.features.models.status);
        setCards(c);
      })
      .catch((e) => setError(String(e.message || e)));
  }, []);

  return (
    <AppShell
      title="Models"
      subtitle="Provider catalog + setup guidance"
      actions={<StatusBadge status="beta" />}
    >
      {error && <p style={{ color: "var(--danger)" }}>{error}</p>}
      <p className="muted">{capsDetail || "Provider API keys are configured via environment today."}</p>
      <h2 style={{ fontSize: "1rem" }}>Connected catalog</h2>
      <div className="grid-cards">
        {providers.map((p) => (
          <div key={p.id} className="panel stack">
            <strong>{p.name}</strong>
            <div className="row">
              <span className={`status-dot ${p.circuit_open ? "err" : "ok"}`} />
              {p.circuit_open ? "circuit open" : "available"}
            </div>
            <div className="row">
              {p.privacy_local && <span className="pill">local</span>}
              {p.supports_tools && <span className="pill">tools</span>}
              {p.openai_compatible && <span className="pill">openai-compat</span>}
            </div>
          </div>
        ))}
      </div>
      {cards.length > 0 && (
        <>
          <h2 style={{ fontSize: "1rem", marginTop: "1.5rem" }}>How to connect keys</h2>
          <div className="grid-cards">
            {cards.map((c) => (
              <div key={c.id} className="panel stack">
                <strong>{c.title}</strong>
                <span className="muted">{c.why}</span>
                <code style={{ fontSize: 12 }}>{c.env_key}</code>
                <ol style={{ margin: 0, paddingLeft: "1.1rem", color: "var(--muted)", fontSize: 13 }}>
                  {c.steps.map((s) => (
                    <li key={s}>{s}</li>
                  ))}
                </ol>
              </div>
            ))}
          </div>
        </>
      )}
    </AppShell>
  );
}
