"use client";

import { useEffect, useMemo, useState } from "react";
import AppShell from "../../components/AppShell";
import { api, getToken } from "../../lib/api";

type Task = {
  id: string;
  title: string;
  status: string;
  agent_id?: string | null;
  handler?: string;
  attempts?: number;
  needs_confirmation?: boolean;
  checkpoint?: Record<string, unknown>;
  result?: Record<string, unknown>;
  created_at?: string;
  updated_at?: string;
};

export default function TasksPage() {
  const [tasks, setTasks] = useState<Task[]>([]);
  const [selected, setSelected] = useState<Task | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [title, setTitle] = useState("");

  const qsId = useMemo(() => {
    if (typeof window === "undefined") return null;
    return new URLSearchParams(window.location.search).get("id");
  }, []);

  async function refresh() {
    const list = await api<Task[]>("/api/v1/tasks");
    setTasks(list);
    if (qsId) {
      const hit = list.find((t) => t.id === qsId);
      if (hit) setSelected(hit);
    }
  }

  useEffect(() => {
    if (!getToken()) {
      setError("Sign in from Home first");
      return;
    }
    refresh().catch((e) => setError(String(e.message || e)));
  }, []);

  async function openTask(id: string) {
    setError(null);
    try {
      const t = await api<Task>(`/api/v1/tasks/${id}`);
      setSelected(t);
    } catch (e) {
      setError(String(e));
    }
  }

  async function act(path: string) {
    if (!selected) return;
    setBusy(true);
    setError(null);
    try {
      const t = await api<Task>(path, { method: "POST" });
      setSelected(t);
      await refresh();
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }

  async function createTask() {
    if (!title.trim()) return;
    setBusy(true);
    setError(null);
    try {
      const created = await api<{ id: string }>("/api/v1/tasks", {
        method: "POST",
        json: { title: title.trim(), needs_confirmation: false, handler: "echo" },
      });
      setTitle("");
      await refresh();
      await openTask(created.id);
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <AppShell title="Tasks" subtitle="Durable work — statuses match the task engine">
      {error && <p style={{ color: "var(--danger)" }}>{error}</p>}
      <div style={{ display: "grid", gridTemplateColumns: "1fr 1.2fr", gap: "1rem" }}>
        <section className="panel stack">
          <div className="row">
            <input
              placeholder="New task title"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              style={{ flex: 1 }}
            />
            <button type="button" disabled={busy} onClick={() => void createTask()}>
              Create
            </button>
          </div>
          {tasks.length === 0 && <p className="empty">No tasks yet</p>}
          {tasks.map((t) => (
            <button
              key={t.id}
              type="button"
              className="secondary"
              style={{
                textAlign: "left",
                background: selected?.id === t.id ? "#13231f" : undefined,
              }}
              onClick={() => void openTask(t.id)}
            >
              <div>{t.title}</div>
              <div className="muted" style={{ fontSize: 12 }}>
                {t.status}
                {t.handler ? ` · ${t.handler}` : ""}
              </div>
            </button>
          ))}
        </section>

        <section className="panel stack">
          {!selected && <p className="empty">Select a task</p>}
          {selected && (
            <>
              <h2 style={{ margin: 0 }}>{selected.title}</h2>
              <div className="row">
                <span className="pill">{selected.status}</span>
                {selected.handler && <span className="pill">handler: {selected.handler}</span>}
                {selected.agent_id && <span className="pill">agent: {selected.agent_id}</span>}
                {selected.attempts != null && <span className="pill">attempts: {selected.attempts}</span>}
              </div>
              <div className="row">
                {selected.needs_confirmation || selected.status === "waiting_confirmation" ? (
                  <button type="button" disabled={busy} onClick={() => void act(`/api/v1/tasks/${selected.id}/confirm`)}>
                    Confirm
                  </button>
                ) : null}
                <button type="button" disabled={busy} onClick={() => void act(`/api/v1/tasks/${selected.id}/run`)}>
                  Run
                </button>
                <button type="button" className="secondary" disabled={busy} onClick={() => void act(`/api/v1/tasks/${selected.id}/resume`)}>
                  Resume
                </button>
                <button type="button" className="secondary" disabled={busy} onClick={() => void act(`/api/v1/tasks/${selected.id}/cancel`)}>
                  Cancel
                </button>
              </div>
              <div>
                <strong>Result</strong>
                <pre style={{ whiteSpace: "pre-wrap", fontFamily: "var(--mono)", fontSize: 12 }}>
                  {JSON.stringify(selected.result || {}, null, 2)}
                </pre>
              </div>
              <div>
                <strong>Checkpoint</strong>
                <pre style={{ whiteSpace: "pre-wrap", fontFamily: "var(--mono)", fontSize: 12 }}>
                  {JSON.stringify(selected.checkpoint || {}, null, 2)}
                </pre>
              </div>
              <p className="muted" style={{ fontSize: 12 }}>
                Updated {selected.updated_at || "—"} · Created {selected.created_at || "—"}
              </p>
            </>
          )}
        </section>
      </div>
    </AppShell>
  );
}
