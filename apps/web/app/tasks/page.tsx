"use client";

import { useEffect, useMemo, useState } from "react";
import AppShell from "../../components/AppShell";
import { api, API_URL, getToken } from "../../lib/api";

type TaskDiagnostics = {
  public_state?: string;
  engine_status?: string;
  error?: string | null;
  retryable?: boolean | null;
  attempts?: number;
  max_attempts?: number;
  lease_owner?: string | null;
  fencing_token?: number;
  correlation_id?: string | null;
  payload_ref?: string | null;
  handler?: string | null;
  hints?: string[];
  cancel_requested?: boolean;
};

type Task = {
  id: string;
  title: string;
  status: string;
  public_state?: string;
  agent_id?: string | null;
  handler?: string;
  kind?: string;
  attempts?: number;
  needs_confirmation?: boolean;
  dead_letter_reason?: string | null;
  correlation_id?: string | null;
  fencing_token?: number;
  lease_until?: number | null;
  diagnostics?: TaskDiagnostics;
  envelope?: Record<string, unknown>;
  checkpoint?: Record<string, unknown>;
  result?: Record<string, unknown>;
  created_at?: string;
  updated_at?: string;
};

const STATE_TONE: Record<string, string> = {
  queued: "#3d6b5a",
  running: "#2a5a8a",
  scheduled: "#6b5a3d",
  retrying: "#8a6a2a",
  waiting_approval: "#6b3d5a",
  waiting_confirmation: "#6b3d5a",
  completed: "#2d6b3d",
  failed: "#8a2a2a",
  dead_letter: "#5a1a1a",
  cancelled: "#555",
  expired: "#555",
};

function stateLabel(t: Task): string {
  return t.public_state || t.diagnostics?.public_state || t.status;
}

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

  const pub = selected ? stateLabel(selected) : "";
  const needsApproval =
    selected &&
    (selected.needs_confirmation ||
      selected.status === "waiting_confirmation" ||
      selected.status === "waiting_approval" ||
      pub === "waiting_approval");
  const isDeadLetter = selected?.status === "dead_letter";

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
          {tasks.map((t) => {
            const label = stateLabel(t);
            return (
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
                  <span
                    style={{
                      display: "inline-block",
                      padding: "0 6px",
                      borderRadius: 4,
                      background: STATE_TONE[label] || "#333",
                      marginRight: 6,
                    }}
                  >
                    {label}
                  </span>
                  {t.handler ? ` · ${t.handler}` : ""}
                  {t.attempts != null ? ` · a${t.attempts}` : ""}
                </div>
              </button>
            );
          })}
        </section>

        <section className="panel stack">
          {!selected && <p className="empty">Select a task</p>}
          {selected && (
            <>
              <h2 style={{ margin: 0 }}>{selected.title}</h2>
              <div className="row">
                <span
                  className="pill"
                  style={{ background: STATE_TONE[pub] || undefined }}
                >
                  {pub}
                </span>
                {selected.status !== pub && (
                  <span className="pill">engine: {selected.status}</span>
                )}
                {selected.handler && <span className="pill">handler: {selected.handler}</span>}
                {selected.kind && <span className="pill">kind: {selected.kind}</span>}
                {selected.agent_id && <span className="pill">agent: {selected.agent_id}</span>}
                {selected.attempts != null && (
                  <span className="pill">attempts: {selected.attempts}</span>
                )}
              </div>
              <div className="row">
                {needsApproval ? (
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => void act(`/api/v1/tasks/${selected.id}/confirm`)}
                  >
                    Approve
                  </button>
                ) : null}
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => void act(`/api/v1/tasks/${selected.id}/run`)}
                >
                  Run
                </button>
                <button
                  type="button"
                  className="secondary"
                  disabled={busy}
                  onClick={() => void act(`/api/v1/tasks/${selected.id}/wait?timeout=30`)}
                >
                  Wait
                </button>
                <button
                  type="button"
                  className="secondary"
                  disabled={busy}
                  onClick={() => {
                    setBusy(true);
                    setError(null);
                    const token = getToken();
                    fetch(`${API_URL}/api/v1/tasks/${selected.id}/events?timeout=5`, {
                      headers: {
                        Authorization: token ? `Bearer ${token}` : "",
                        Accept: "text/event-stream",
                      },
                    })
                      .then(async (res) => {
                        if (!res.ok) throw new Error(await res.text());
                        const body = await res.text();
                        const line = body.split("\n").find((l) => l.startsWith("data: ") && l.includes("\"id\""));
                        if (line) {
                          setSelected(JSON.parse(line.slice(6)) as Task);
                        } else {
                          await openTask(selected.id);
                        }
                        return refresh();
                      })
                      .catch((e) => setError(String(e)))
                      .finally(() => setBusy(false));
                  }}
                >
                  Monitor
                </button>
                <button
                  type="button"
                  className="secondary"
                  disabled={busy}
                  onClick={() => void act(`/api/v1/tasks/${selected.id}/resume`)}
                >
                  Resume
                </button>
                <button
                  type="button"
                  className="secondary"
                  disabled={busy}
                  onClick={() => void act(`/api/v1/tasks/${selected.id}/cancel`)}
                >
                  Cancel
                </button>
                {isDeadLetter ? (
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => void act(`/api/v1/tasks/${selected.id}/replay`)}
                  >
                    Replay DLQ
                  </button>
                ) : null}
              </div>
              {selected.diagnostics && (
                <div>
                  <strong>Diagnostics</strong>
                  {selected.diagnostics.error && (
                    <p style={{ color: "var(--danger)", margin: "0.25rem 0" }}>
                      {String(selected.diagnostics.error)}
                      {selected.dead_letter_reason
                        ? ` · ${selected.dead_letter_reason}`
                        : ""}
                    </p>
                  )}
                  <ul className="muted" style={{ fontSize: 12, margin: "0.25rem 0" }}>
                    {(selected.diagnostics.hints || []).map((h) => (
                      <li key={h}>{h}</li>
                    ))}
                  </ul>
                  <pre style={{ whiteSpace: "pre-wrap", fontFamily: "var(--mono)", fontSize: 12 }}>
                    {JSON.stringify(
                      {
                        correlation_id: selected.diagnostics.correlation_id,
                        fencing_token: selected.diagnostics.fencing_token,
                        lease_owner: selected.diagnostics.lease_owner,
                        payload_ref: selected.diagnostics.payload_ref,
                        attempts: selected.diagnostics.attempts,
                        max_attempts: selected.diagnostics.max_attempts,
                      },
                      null,
                      2,
                    )}
                  </pre>
                </div>
              )}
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
