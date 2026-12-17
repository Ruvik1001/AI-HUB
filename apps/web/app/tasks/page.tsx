"use client";

import { useEffect, useState } from "react";
import { api } from "../../lib/api";

type Task = { id: string; title: string; status: string };

export default function TasksPage() {
  const [tasks, setTasks] = useState<Task[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api<Task[]>("/api/v1/tasks")
      .then(setTasks)
      .catch((e) => setError(String(e.message || e)));
  }, []);

  return (
    <main style={{ padding: "2rem", fontFamily: "IBM Plex Sans, sans-serif" }}>
      <h1>Tasks</h1>
      <p>
        <a href="/">← Chat</a>
      </p>
      {error && <p style={{ color: "crimson" }}>{error}</p>}
      <ul>
        {tasks.map((t) => (
          <li key={t.id}>
            <strong>{t.title}</strong> — {t.status}
          </li>
        ))}
      </ul>
      {!error && tasks.length === 0 && <p>No tasks yet.</p>}
    </main>
  );
}
