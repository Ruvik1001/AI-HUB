"use client";

import { FormEvent, useEffect, useState } from "react";
import AppShell, { StatusBadge } from "../../components/AppShell";
import { featureStatus, fetchCapabilities } from "../../lib/capabilities";
import { api, getToken } from "../../lib/api";

type Project = {
  id: string;
  name: string;
  mode: string;
  git_url?: string | null;
  local_alias?: string | null;
  meta?: Record<string, unknown>;
};

export default function ProjectsPage() {
  const [items, setItems] = useState<Project[]>([]);
  const [name, setName] = useState("");
  const [gitUrl, setGitUrl] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [note, setNote] = useState("");
  const [capStatus, setCapStatus] = useState("unavailable");

  async function refresh() {
    const [items, caps] = await Promise.all([
      api<Project[]>("/api/v1/projects"),
      fetchCapabilities().catch(() => null),
    ]);
    setItems(items);
    setCapStatus(featureStatus(caps, "projects"));
  }

  useEffect(() => {
    if (!getToken()) {
      setError("Sign in from Home first");
      return;
    }
    refresh().catch((e) => setError(String(e.message || e)));
  }, []);

  async function onCreate(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setNote("");
    try {
      await api("/api/v1/projects", {
        method: "POST",
        json: { name, mode: "remote", git_url: gitUrl },
      });
      setName("");
      setGitUrl("");
      await refresh();
    } catch (err) {
      setError(String(err));
    }
  }

  async function indexProject(id: string) {
    setNote("");
    setError(null);
    try {
      const out = await api<{ ok: boolean; status: string; error?: string; languages?: string[] }>(
        `/api/v1/projects/${id}/index`,
        { method: "POST" }
      );
      setNote(
        out.ok
          ? `Indexed (${(out.languages || []).join(", ") || "structure"})`
          : `Index ${out.status}: ${out.error || "failed"}`
      );
      await refresh();
    } catch (err) {
      setError(String(err));
    }
  }

  return (
    <AppShell
      title="Projects"
      subtitle="Remote Git (allowlisted hosts) · Indexer is BETA"
      actions={<StatusBadge status={capStatus} />}
    >
      {error && <p style={{ color: "var(--danger)" }}>{error}</p>}
      {note && <p className="muted">{note}</p>}
      <form className="panel stack" onSubmit={onCreate} style={{ marginBottom: "1rem", maxWidth: 560 }}>
        <strong>Add remote project</strong>
        <input placeholder="Name" value={name} onChange={(e) => setName(e.target.value)} required />
        <input
          placeholder="https://github.com/org/repo.git"
          value={gitUrl}
          onChange={(e) => setGitUrl(e.target.value)}
          required
        />
        <button type="submit">Create</button>
        <p className="muted" style={{ margin: 0, fontSize: 13 }}>
          Clone hosts are allowlisted (github.com, gitlab.com, …). Non-allowlisted hosts fail closed.
        </p>
      </form>
      <div className="grid-cards">
        {items.map((p) => (
          <div key={p.id} className="panel stack">
            <strong>{p.name}</strong>
            <span className="muted">{p.mode}</span>
            {p.git_url && <span className="muted" style={{ fontSize: 12 }}>{p.git_url}</span>}
            <span className="pill">
              index: {String((p.meta || {}).index_status || "none")}
            </span>
            {p.mode === "remote" && (
              <button type="button" className="secondary" onClick={() => void indexProject(p.id)}>
                Refresh index
              </button>
            )}
          </div>
        ))}
        {items.length === 0 && <p className="empty">No projects</p>}
      </div>
    </AppShell>
  );
}
