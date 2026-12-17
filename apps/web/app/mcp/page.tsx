"use client";

import { useEffect, useState } from "react";
import { api } from "../../lib/api";

export default function McpPage() {
  const [servers, setServers] = useState<unknown[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api<unknown[]>("/api/v1/mcp/servers")
      .then(setServers)
      .catch((e) => setError(String(e.message || e)));
  }, []);

  return (
    <main style={{ padding: "2rem", fontFamily: "IBM Plex Sans, sans-serif" }}>
      <h1>MCP Servers</h1>
      <p>
        <a href="/">← Chat</a> · Invoke remains stub until MCP SDK runtime is enabled.
      </p>
      {error && <p style={{ color: "crimson" }}>{error}</p>}
      <pre style={{ whiteSpace: "pre-wrap", background: "#111", color: "#eee", padding: "1rem" }}>
        {JSON.stringify(servers, null, 2)}
      </pre>
    </main>
  );
}
