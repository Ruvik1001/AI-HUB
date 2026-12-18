"use client";

import { useEffect, useState } from "react";
import AppShell, { StatusBadge } from "../../components/AppShell";
import { featureStatus, fetchCapabilities } from "../../lib/capabilities";
import { api, getToken } from "../../lib/api";

type SkillRow = {
  id: string;
  name: string;
  version: string;
  category: string;
  status: string;
  trust_level: string;
  risk_level: string;
  license?: string;
  content_hash?: string | null;
  summary?: string;
};

type SelectPreview = {
  intents: string[];
  selected: { id: string; reasons: string[]; score: number; name?: string }[];
  rejected: { id: string; reasons: string[] }[];
  warnings?: string[];
  explanation?: string;
};

export default function SkillsPage() {
  const [skills, setSkills] = useState<SkillRow[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState("production 502 spike on checkout");
  const [preview, setPreview] = useState<SelectPreview | null>(null);
  const [dash, setDash] = useState<string>("");
  const [capStatus, setCapStatus] = useState("unavailable");

  useEffect(() => {
    if (!getToken()) {
      setError("Sign in from Home first");
      return;
    }
    Promise.all([
      api<{ skills: SkillRow[] }>("/api/v1/skills?include_disabled=true"),
      fetchCapabilities().catch(() => null),
    ])
      .then(([r, caps]) => {
        setSkills(r.skills || []);
        setCapStatus(featureStatus(caps, "skills"));
      })
      .catch((e) => setError(String(e.message || e)));
  }, []);

  async function runSelect() {
    const p = await api<SelectPreview>("/api/v1/skills/select", {
      method: "POST",
      body: JSON.stringify({ message, mode: "debug", limit: 8 }),
    });
    setPreview(p);
  }

  async function loadEvals() {
    const d = await api<{
      selection: { totals: { avg_success_rate: number } };
      execution: { totals: { avg_execution_score: number } };
      note: string;
    }>("/api/v1/skills/evals/dashboard");
    setDash(
      `selection avg ${d.selection.totals.avg_success_rate} · execution avg ${d.execution.totals.avg_execution_score} — ${d.note}`,
    );
  }

  const approved = skills.filter((s) => s.status === "approved");

  return (
    <AppShell
      title="Skills"
      subtitle="Versioned procedures — inspect status, selection reasons, evals (not agent personas)"
      actions={<StatusBadge status={capStatus} />}
    >
      {error && <p style={{ color: "var(--danger)" }}>{error}</p>}
      <p className="muted" style={{ fontSize: 13 }}>
        Installed {skills.length} · approved {approved.length}. Imported stay quarantined until
        review. Package text is never executed as code.
      </p>

      <section className="panel stack" style={{ marginBottom: "1rem" }}>
        <h2 style={{ margin: 0, fontSize: "1rem" }}>Why was a skill selected?</h2>
        <textarea
          value={message}
          onChange={(e) => setMessage(e.target.value)}
          rows={2}
          style={{ width: "100%" }}
        />
        <div className="row">
          <button type="button" onClick={() => void runSelect().catch((e) => setError(String(e)))}>
            Preview selection
          </button>
          <button
            type="button"
            className="secondary"
            onClick={() => void loadEvals().catch((e) => setError(String(e)))}
          >
            Eval dashboard
          </button>
        </div>
        {dash && <p className="muted" style={{ fontSize: 13 }}>{dash}</p>}
        {preview && (
          <div className="stack" style={{ fontSize: 13 }}>
            <span className="muted">{preview.explanation}</span>
            <strong>Intents:</strong> {(preview.intents || []).join(", ") || "—"}
            {(preview.warnings || []).length > 0 && (
              <p style={{ color: "var(--danger)" }}>Warnings: {preview.warnings!.join("; ")}</p>
            )}
            <ul style={{ margin: 0, paddingLeft: "1.1rem" }}>
              {preview.selected.map((s) => (
                <li key={s.id}>
                  <strong>{s.name || s.id}</strong> — {s.reasons.join(", ")} (score {s.score})
                </li>
              ))}
            </ul>
          </div>
        )}
      </section>

      <div className="grid-cards">
        {skills.map((s) => (
          <div key={s.id} className="panel stack">
            <strong>{s.name}</strong>
            <span className="muted" style={{ fontSize: 12 }}>
              {s.id}@{s.version} · {s.category}
            </span>
            <div className="row">
              <span className="pill">{s.status}</span>
              <span className="pill">{s.trust_level}</span>
              <span className="pill">{s.risk_level}</span>
            </div>
            {s.content_hash && (
              <span className="muted" style={{ fontSize: 11 }}>
                hash {s.content_hash}
              </span>
            )}
            <span className="muted" style={{ fontSize: 13 }}>
              {s.summary || "—"}
            </span>
          </div>
        ))}
      </div>
    </AppShell>
  );
}
