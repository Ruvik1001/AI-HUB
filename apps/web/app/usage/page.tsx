"use client";

import { useEffect, useState } from "react";
import AppShell from "../../components/AppShell";
import { api, getToken } from "../../lib/api";

type Usage = {
  daily_spend: number;
  monthly_spend: number;
  hub_monthly_spend: number;
  reserved_usd?: number;
  alerts?: string[];
  limits: {
    daily_usd: number;
    monthly_usd: number;
    hub_monthly_usd: number;
    project_monthly_usd?: number | null;
  };
};

type ProviderStatus = {
  id: string;
  name: string;
  configured: boolean;
  adapter_ready: boolean;
  base_url_host?: string | null;
  key_fingerprint?: string | null;
  capabilities?: Record<string, unknown>;
  circuit?: { open?: boolean; last_error?: string | null };
  limitations?: string[];
};

export default function UsagePage() {
  const [data, setData] = useState<Usage | null>(null);
  const [providers, setProviders] = useState<ProviderStatus[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!getToken()) {
      setError("Sign in from Home first");
      return;
    }
    Promise.all([
      api<Usage>("/api/v1/usage/summary"),
      api<ProviderStatus[]>("/api/v1/providers"),
    ])
      .then(([u, p]) => {
        setData(u);
        setProviders(p);
      })
      .catch((e) => setError(String(e.message || e)));
  }, []);

  async function exportUsage(fmt: "json" | "csv") {
    const payload = await api<unknown>(`/api/v1/usage/export?fmt=${fmt}&days=30`);
    const blob = new Blob(
      [typeof payload === "string" ? payload : JSON.stringify(payload, null, 2)],
      { type: fmt === "csv" ? "text/csv" : "application/json" },
    );
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `usage.${fmt}`;
    a.click();
  }

  return (
    <AppShell title="Usage" subtitle="Ledger + provider diagnostics — keys never shown">
      {error && <p style={{ color: "var(--danger)" }}>{error}</p>}
      {data && (
        <div className="grid-cards">
          <div className="panel stack">
            <strong>Today</strong>
            <div style={{ fontSize: "1.5rem", fontWeight: 700 }}>${data.daily_spend.toFixed(4)}</div>
            <span className="muted">limit ${data.limits.daily_usd}</span>
          </div>
          <div className="panel stack">
            <strong>This month</strong>
            <div style={{ fontSize: "1.5rem", fontWeight: 700 }}>${data.monthly_spend.toFixed(4)}</div>
            <span className="muted">limit ${data.limits.monthly_usd}</span>
          </div>
          <div className="panel stack">
            <strong>Hub month</strong>
            <div style={{ fontSize: "1.5rem", fontWeight: 700 }}>
              ${data.hub_monthly_spend.toFixed(4)}
            </div>
            <span className="muted">limit ${data.limits.hub_monthly_usd}</span>
          </div>
          <div className="panel stack">
            <strong>Reserved (in-flight)</strong>
            <div style={{ fontSize: "1.5rem", fontWeight: 700 }}>
              ${(data.reserved_usd ?? 0).toFixed(4)}
            </div>
            <span className="muted">concurrent budget holds</span>
          </div>
        </div>
      )}
      {data?.alerts && data.alerts.length > 0 && (
        <p style={{ color: "var(--danger)" }}>Alerts: {data.alerts.join(", ")}</p>
      )}
      <div className="row" style={{ marginTop: "1rem" }}>
        <button type="button" className="secondary" onClick={() => void exportUsage("csv")}>
          Export CSV
        </button>
        <button type="button" className="secondary" onClick={() => void exportUsage("json")}>
          Export JSON
        </button>
      </div>

      <section className="panel stack" style={{ marginTop: "1.5rem" }}>
        <h2 style={{ margin: 0 }}>Providers</h2>
        <p className="muted" style={{ fontSize: 13 }}>
          Configured keys shown as fingerprints only. Anthropic native API is catalogued but not
          wired through OpenAI-compat chat.
        </p>
        {providers.length === 0 && <p className="empty">No provider metadata</p>}
        {providers.map((p) => (
          <div
            key={p.id}
            style={{
              display: "grid",
              gridTemplateColumns: "1fr auto",
              gap: "0.5rem",
              borderTop: "1px solid #24352f",
              paddingTop: "0.5rem",
            }}
          >
            <div>
              <strong>{p.name}</strong>{" "}
              <span className="muted" style={{ fontSize: 12 }}>
                {p.base_url_host || "—"}
                {p.key_fingerprint ? ` · key ${p.key_fingerprint}` : ""}
              </span>
              <div className="muted" style={{ fontSize: 12 }}>
                {(p.limitations || []).join(" · ") || "—"}
                {p.circuit?.open ? ` · circuit open: ${p.circuit.last_error || "cooling"}` : ""}
              </div>
            </div>
            <div className="row">
              <span className="pill">{p.configured ? "configured" : "not configured"}</span>
              <span className="pill">{p.adapter_ready ? "adapter ready" : "not ready"}</span>
            </div>
          </div>
        ))}
      </section>
    </AppShell>
  );
}
