"use client";

import { useEffect, useState } from "react";
import AppShell, { StatusBadge } from "../../components/AppShell";
import { api, getToken } from "../../lib/api";

type Server = { id: string; name: string; transport: string; enabled?: boolean };

export default function McpPage() {
  const [servers, setServers] = useState<Server[]>([]);
  const [templates, setTemplates] = useState<unknown[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!getToken()) {
      setError("Sign in from Home first");
      return;
    }
    Promise.all([
      api<Server[]>("/api/v1/mcp/servers"),
      api<unknown[]>("/api/v1/mcp/templates"),
    ])
      .then(([s, t]) => {
        setServers(s);
        setTemplates(t);
      })
      .catch((e) => setError(String(e.message || e)));
  }, []);

  return (
    <AppShell
      title="Tools · MCP"
      subtitle="Experimental — STDIO runtime requires enabled_runtime + command"
      actions={<StatusBadge status="experimental" />}
    >
      {error && <p style={{ color: "var(--danger)" }}>{error}</p>}
      <p className="muted">
        Grants are required before invoke. Successful invoke is not claimed unless the STDIO server runs.
      </p>
      <h2 style={{ fontSize: "1rem" }}>Registered servers</h2>
      <div className="grid-cards">
        {servers.map((s) => (
          <div key={s.id} className="panel stack">
            <strong>{s.name}</strong>
            <span className="pill">{s.transport}</span>
            <span className="muted" style={{ fontSize: 12 }}>{s.id}</span>
          </div>
        ))}
        {servers.length === 0 && <p className="empty">No MCP servers registered</p>}
      </div>
      <h2 style={{ fontSize: "1rem", marginTop: "1.25rem" }}>Templates</h2>
      <pre className="panel" style={{ whiteSpace: "pre-wrap", fontFamily: "var(--mono)", fontSize: 12 }}>
        {JSON.stringify(templates, null, 2)}
      </pre>
    </AppShell>
  );
}
