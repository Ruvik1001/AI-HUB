"use client";

import { FormEvent, useEffect, useState } from "react";
import AppShell, { StatusBadge } from "../../components/AppShell";
import { AuthRequired, ErrorPanel, LoadingState } from "../../components/ui";
import { featureDetail, featureStatus, fetchCapabilities, Capabilities } from "../../lib/capabilities";
import { api, getToken } from "../../lib/api";

type Provider = {
  id: string;
  name: string;
  openai_compatible?: boolean;
  supports_tools?: boolean;
  supports_vision?: boolean;
  privacy_local?: boolean;
  circuit_open?: boolean;
  configured?: boolean;
  adapter_ready?: boolean;
  limitations?: string[];
  key_fingerprint?: string | null;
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
  const [error, setError] = useState<unknown>(null);
  const [caps, setCaps] = useState<Capabilities | null>(null);
  const [loading, setLoading] = useState(true);
  const [secretProvider, setSecretProvider] = useState("openrouter");
  const [secretValue, setSecretValue] = useState("");
  const [secretResult, setSecretResult] = useState<string | null>(null);

  async function load() {
    if (!getToken()) {
      setLoading(false);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const [p, c, cardsRes] = await Promise.all([
        api<Provider[]>("/api/v1/providers"),
        fetchCapabilities(),
        api<Card[]>("/api/v1/secrets/cards").catch(() => [] as Card[]),
      ]);
      setProviders(p);
      setCaps(c);
      setCards(cardsRes);
      if (cardsRes[0]) setSecretProvider(cardsRes[0].id);
    } catch (e) {
      setError(e);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void load();
  }, []);

  async function onFormatCheck(e: FormEvent) {
    e.preventDefault();
    setSecretResult(null);
    try {
      const res = await api<{ ok: boolean; last4: string; message: string; live_connect?: boolean }>(
        "/api/v1/secrets/test",
        { method: "POST", json: { provider: secretProvider, value: secretValue } }
      );
      setSecretResult(
        `${res.message} (…${res.last4}). live_connect=${res.live_connect === true}. Set host env to activate.`
      );
    } catch (err) {
      setSecretResult(String(err));
    }
  }

  if (!getToken()) {
    return (
      <AppShell title="Models">
        <AuthRequired />
      </AppShell>
    );
  }

  const modelsStatus = featureStatus(caps, "models");

  return (
    <AppShell
      title="Models"
      subtitle={featureDetail(caps, "models") || "Provider catalog + setup guidance"}
      actions={<StatusBadge status={modelsStatus} />}
    >
      {loading && <LoadingState />}
      {error != null && <ErrorPanel error={error} onRetry={() => void load()} />}
      <p className="muted">
        Status from runtime capabilities — not a hardcoded beta badge. Keys are configured via host environment today.
      </p>
      <h2 style={{ fontSize: "1rem" }}>Provider catalog (actual config)</h2>
      <div className="grid-cards">
        {providers.map((p) => (
          <div key={p.id} className="panel stack">
            <strong>{p.name}</strong>
            <div className="row">
              <span
                className={`status-dot ${
                  p.circuit_open ? "err" : p.adapter_ready ? "ok" : "warn"
                }`}
              />
              {p.circuit_open
                ? "circuit open"
                : p.adapter_ready
                  ? "adapter ready"
                  : p.configured
                    ? "configured, not ready"
                    : "not configured"}
            </div>
            <div className="row">
              {p.privacy_local && <span className="pill">local</span>}
              {p.supports_tools && <span className="pill">tools</span>}
              {p.supports_vision && <span className="pill">vision</span>}
              {p.openai_compatible && <span className="pill">openai-compat</span>}
            </div>
            {p.key_fingerprint && (
              <span className="muted" style={{ fontSize: 12 }}>
                key {p.key_fingerprint}
              </span>
            )}
            {(p.limitations || []).length > 0 && (
              <span className="muted" style={{ fontSize: 12 }}>
                {(p.limitations || []).slice(0, 3).join(" · ")}
              </span>
            )}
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
          <form className="panel stack" style={{ marginTop: "1rem" }} onSubmit={onFormatCheck}>
            <strong>Format check (not live connect)</strong>
            <p className="muted" style={{ margin: 0, fontSize: 13 }}>
              API stub validates length only — does not store secrets or probe the provider.
            </p>
            <select value={secretProvider} onChange={(e) => setSecretProvider(e.target.value)}>
              {cards.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.title}
                </option>
              ))}
            </select>
            <input
              type="password"
              autoComplete="off"
              value={secretValue}
              onChange={(e) => setSecretValue(e.target.value)}
              placeholder="Paste key for format check"
            />
            <button type="submit">Run format check</button>
            {secretResult && (
              <p role="status" className="muted" style={{ fontSize: 13 }}>
                {secretResult}
              </p>
            )}
          </form>
        </>
      )}
    </AppShell>
  );
}
