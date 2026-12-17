"use client";

import { useEffect, useState } from "react";
import { api } from "../../lib/api";

export default function UsagePage() {
  const [data, setData] = useState<unknown>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api("/api/v1/usage/summary?days=7")
      .then(setData)
      .catch((e) => setError(String(e.message || e)));
  }, []);

  return (
    <main style={{ padding: "2rem", fontFamily: "IBM Plex Sans, sans-serif" }}>
      <h1>Usage</h1>
      <p>
        <a href="/">← Chat</a>
      </p>
      {error && <p style={{ color: "crimson" }}>{error}</p>}
      <pre style={{ whiteSpace: "pre-wrap", background: "#111", color: "#eee", padding: "1rem" }}>
        {data ? JSON.stringify(data, null, 2) : "Loading…"}
      </pre>
    </main>
  );
}
