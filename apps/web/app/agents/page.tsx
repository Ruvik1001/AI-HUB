"use client";

import { useEffect, useMemo, useState } from "react";
import AppShell from "../../components/AppShell";
import { api, getToken } from "../../lib/api";

type Agent = {
  id: string;
  name: string;
  goal: string;
  model_tier: string;
  category: string;
};

export default function AgentsPage() {
  const [agents, setAgents] = useState<Agent[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [q, setQ] = useState("");

  useEffect(() => {
    if (!getToken()) {
      setError("Sign in from Home first");
      return;
    }
    api<Agent[]>("/api/v1/agents")
      .then(setAgents)
      .catch((e) => setError(String(e.message || e)));
  }, []);

  const grouped = useMemo(() => {
    const map = new Map<string, Agent[]>();
    for (const a of agents) {
      if (q && !`${a.name} ${a.goal} ${a.category}`.toLowerCase().includes(q.toLowerCase())) continue;
      const cat = a.category || "general";
      if (!map.has(cat)) map.set(cat, []);
      map.get(cat)!.push(a);
    }
    return [...map.entries()].sort((a, b) => a[0].localeCompare(b[0]));
  }, [agents, q]);

  return (
    <AppShell title="Agents" subtitle="Pick a specialist in Chat · catalog is live from the API">
      {error && <p style={{ color: "var(--danger)" }}>{error}</p>}
      <input
        placeholder="Filter agents…"
        value={q}
        onChange={(e) => setQ(e.target.value)}
        style={{ maxWidth: 360, marginBottom: "1rem" }}
      />
      {grouped.map(([cat, list]) => (
        <section key={cat} style={{ marginBottom: "1.25rem" }}>
          <h2 style={{ fontSize: "1rem", textTransform: "capitalize" }}>{cat}</h2>
          <div className="grid-cards">
            {list.map((a) => (
              <div key={a.id} className="panel stack">
                <strong>{a.name}</strong>
                <span className="muted" style={{ fontSize: 13 }}>{a.goal}</span>
                <div className="row">
                  <span className="pill">{a.id}</span>
                  <span className="pill">tier: {a.model_tier}</span>
                </div>
              </div>
            ))}
          </div>
        </section>
      ))}
      {!error && agents.length === 0 && <p className="empty">No agents</p>}
    </AppShell>
  );
}
