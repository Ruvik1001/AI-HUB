"use client";

import { useEffect, useState } from "react";
import AppShell from "../../components/AppShell";
import { api, getToken } from "../../lib/api";

type Usage = {
  daily_spend: number;
  monthly_spend: number;
  hub_monthly_spend: number;
  limits: { daily_usd: number; monthly_usd: number; hub_monthly_usd: number };
};

export default function UsagePage() {
  const [data, setData] = useState<Usage | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!getToken()) {
      setError("Sign in from Home first");
      return;
    }
    api<Usage>("/api/v1/usage/summary")
      .then(setData)
      .catch((e) => setError(String(e.message || e)));
  }, []);

  async function exportUsage(fmt: "json" | "csv") {
    const payload = await api<unknown>(`/api/v1/usage/export?fmt=${fmt}&days=30`);
    const blob = new Blob(
      [typeof payload === "string" ? payload : JSON.stringify(payload, null, 2)],
      { type: fmt === "csv" ? "text/csv" : "application/json" }
    );
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `usage.${fmt}`;
    a.click();
  }

  return (
    <AppShell title="Usage" subtitle="Real ledger totals — not estimates">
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
            <div style={{ fontSize: "1.5rem", fontWeight: 700 }}>${data.hub_monthly_spend.toFixed(4)}</div>
            <span className="muted">limit ${data.limits.hub_monthly_usd}</span>
          </div>
        </div>
      )}
      <div className="row" style={{ marginTop: "1rem" }}>
        <button type="button" className="secondary" onClick={() => void exportUsage("csv")}>
          Export CSV
        </button>
        <button type="button" className="secondary" onClick={() => void exportUsage("json")}>
          Export JSON
        </button>
      </div>
    </AppShell>
  );
}
