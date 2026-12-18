"use client";

import { useEffect, useState } from "react";
import AppShell, { StatusBadge } from "../../components/AppShell";
import { featureStatus, fetchCapabilities } from "../../lib/capabilities";
import { api, getToken } from "../../lib/api";

type Connector = {
  provider_id: string;
  display_name: string;
  readiness: string;
  category: string;
  live_e2e?: string;
  mock_e2e?: string;
  required_scopes?: string[];
  notes?: string;
};

type Connection = {
  id: string;
  provider: string;
  status: string;
  scopes: string[];
  external_account_id?: string;
  health?: { ok?: boolean; error?: string };
  last_error?: string;
  last_sync_at?: string | null;
  token?: { has_access_token?: boolean };
};

export default function IntegrationsPage() {
  const [connectors, setConnectors] = useState<Connector[]>([]);
  const [notShipped, setNotShipped] = useState<{ provider_id: string; reason: string }[]>([]);
  const [connections, setConnections] = useState<Connection[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [capStatus, setCapStatus] = useState("unavailable");

  async function refresh() {
    const [cat, cons, caps] = await Promise.all([
      api<{ connectors: Connector[]; not_shipped: { provider_id: string; reason: string }[] } | Connector[]>(
        "/api/v1/integrations/connectors?full=true",
      ),
      api<Connection[]>("/api/v1/integrations/connections"),
      fetchCapabilities().catch(() => null),
    ]);
    if (Array.isArray(cat)) {
      setConnectors(cat);
      setNotShipped([]);
    } else {
      setConnectors(cat.connectors || []);
      setNotShipped(cat.not_shipped || []);
    }
    setConnections(cons);
    setCapStatus(featureStatus(caps, "integrations"));
  }

  useEffect(() => {
    if (!getToken()) {
      setError("Sign in from Home first");
      return;
    }
    refresh().catch((e) => setError(String(e.message || e)));
  }, []);

  async function runDiagnostics(id: string) {
    setBusy(id);
    try {
      await api(`/api/v1/integrations/connections/${id}/diagnostics`, { method: "POST", body: "{}" });
      await refresh();
    } catch (e) {
      setError(String((e as Error).message || e));
    } finally {
      setBusy(null);
    }
  }

  async function revoke(id: string) {
    setBusy(id);
    try {
      await api(`/api/v1/integrations/connections/${id}/revoke`, { method: "POST", body: "{}" });
      await refresh();
    } catch (e) {
      setError(String((e as Error).message || e));
    } finally {
      setBusy(null);
    }
  }

  return (
    <AppShell
      title="Integrations"
      subtitle="Connectors show connected only after credential health succeeds — tokens never displayed"
      actions={<StatusBadge status={capStatus} />}
    >
      {error && <p style={{ color: "var(--danger)" }}>{error}</p>}

      <p className="muted" style={{ fontSize: 13, marginBottom: "1rem" }}>
        OAuth “Connect” wizard is not in this UI yet — start connections via API/docs. Existing connections show scopes,
        health, last sync, and revoke. Do not treat catalog rows as connected.
      </p>
      <section className="panel stack" style={{ marginBottom: "1rem" }}>
        <h2 style={{ margin: 0, fontSize: "1rem" }}>Your connections</h2>
        {connections.length === 0 && <p className="empty">No connections yet</p>}
        {connections.map((c) => (
          <div
            key={c.id}
            style={{
              display: "grid",
              gridTemplateColumns: "1fr auto",
              gap: "0.5rem",
              borderTop: "1px solid #24352f",
              paddingTop: "0.5rem",
            }}
          >
            <div>
              <strong>{c.provider}</strong>{" "}
              <span className="muted" style={{ fontSize: 12 }}>
                {c.external_account_id || "—"} · scopes {(c.scopes || []).join(" ") || "—"}
              </span>
              <div className="muted" style={{ fontSize: 12 }}>
                health: {c.health?.ok ? "ok" : c.health?.error || c.last_error || "—"}
                {c.last_sync_at ? ` · last sync ${c.last_sync_at}` : ""}
                {c.token?.has_access_token ? " · credential present" : " · no credential"}
              </div>
            </div>
            <div className="row">
              <span className="pill">{c.status}</span>
              <button
                type="button"
                className="secondary"
                disabled={busy === c.id}
                onClick={() => void runDiagnostics(c.id)}
              >
                Test
              </button>
              <button
                type="button"
                className="secondary"
                disabled={busy === c.id}
                onClick={() => void revoke(c.id)}
              >
                Revoke
              </button>
            </div>
          </div>
        ))}
      </section>

      <h2 style={{ fontSize: "1rem" }}>Catalog</h2>
      <div className="grid-cards">
        {connectors.map((p) => (
          <div key={p.provider_id} className="panel stack">
            <strong>{p.display_name}</strong>
            <div className="row">
              <span className="pill">{p.readiness}</span>
              <span className="pill">{p.category}</span>
            </div>
            <span className="muted" style={{ fontSize: 12 }}>
              mock E2E: {p.mock_e2e || "—"} · live: {p.live_e2e || "—"}
            </span>
            <span className="muted" style={{ fontSize: 12 }}>
              scopes: {(p.required_scopes || []).join(", ") || "—"}
            </span>
            <span className="muted" style={{ fontSize: 13 }}>
              {p.notes || "—"}
            </span>
          </div>
        ))}
      </div>

      {notShipped.length > 0 && (
        <>
          <h2 style={{ fontSize: "1rem", marginTop: "1.5rem" }}>Not shipped</h2>
          <p className="muted" style={{ fontSize: 13 }}>
            Do not treat these as ready: {notShipped.map((n) => `${n.provider_id} (${n.reason})`).join("; ")}
          </p>
        </>
      )}
    </AppShell>
  );
}
