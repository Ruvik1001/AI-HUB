"""Locust small-team scenarios — login, chat, tasks, webhooks.

Usage:
  locust -f scripts/load/locustfile.py --host http://localhost:8000 --users 5 --spawn-rate 1

Set AIHUB_LOAD_TOKEN for authenticated paths. Without token, only health paths run.
Streaming / MCP / artifact / live webhook paths remain NOT RUN until env + stack ready.
"""

from __future__ import annotations

import os

from locust import HttpUser, between, task


class HubUser(HttpUser):
    wait_time = between(0.5, 2.0)

    def on_start(self) -> None:
        self.token = os.getenv("AIHUB_LOAD_TOKEN", "")

    def _auth(self) -> dict[str, str]:
        h = {"Content-Type": "application/json"}
        if self.token:
            h["Authorization"] = f"Bearer {self.token}"
        return h

    @task(5)
    def health(self) -> None:
        self.client.get("/health")
        self.client.get("/livez")
        self.client.get("/startup")
        self.client.get("/metrics")

    @task(2)
    def chat(self) -> None:
        if not self.token:
            return
        self.client.post(
            "/api/v1/chat",
            json={"message": "ping", "stream": False},
            headers=self._auth(),
        )

    @task(1)
    def enqueue_task(self) -> None:
        if not self.token:
            return
        self.client.post(
            "/api/v1/tasks",
            json={"type": "echo", "payload": {"text": "load"}},
            headers=self._auth(),
        )
