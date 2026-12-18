/**
 * k6 smoke — small-team load (NOT a capacity claim).
 *
 * Usage:
 *   k6 run -e BASE_URL=http://localhost:8000 -e TOKEN=... scripts/load/k6_smoke.js
 *
 * Scenarios: health, login (if TOKEN empty uses /health only), chat, tasks enqueue.
 * Streaming / MCP / artifacts require a live stack — mark NOT RUN if env missing.
 */
import http from "k6/http";
import { check, sleep } from "k6";

const BASE = __ENV.BASE_URL || "http://localhost:8000";
const TOKEN = __ENV.TOKEN || "";

export const options = {
  scenarios: {
    health: {
      executor: "constant-vus",
      vus: 2,
      duration: "30s",
      exec: "health",
    },
    chat: {
      executor: "constant-vus",
      vus: 2,
      duration: "30s",
      exec: "chat",
      startTime: "5s",
    },
    tasks: {
      executor: "constant-vus",
      vus: 1,
      duration: "30s",
      exec: "enqueue",
      startTime: "10s",
    },
  },
  thresholds: {
    http_req_failed: ["rate<0.1"],
    http_req_duration: ["p(95)<5000"],
  },
};

function authHeaders() {
  const h = { "Content-Type": "application/json" };
  if (TOKEN) h.Authorization = `Bearer ${TOKEN}`;
  return h;
}

export function health() {
  const res = http.get(`${BASE}/health`);
  check(res, { "health 200": (r) => r.status === 200 });
  http.get(`${BASE}/livez`);
  http.get(`${BASE}/readyz`);
  http.get(`${BASE}/startup`);
  http.get(`${BASE}/metrics`);
  sleep(0.5);
}

export function chat() {
  if (!TOKEN) {
    // Skip authenticated path honestly
    sleep(1);
    return;
  }
  const res = http.post(
    `${BASE}/api/v1/chat`,
    JSON.stringify({ message: "ping", stream: false }),
    { headers: authHeaders() }
  );
  check(res, { "chat not 5xx": (r) => r.status < 500 });
  sleep(1);
}

export function enqueue() {
  if (!TOKEN) {
    sleep(1);
    return;
  }
  const res = http.post(
    `${BASE}/api/v1/tasks`,
    JSON.stringify({ type: "echo", payload: { text: "load" } }),
    { headers: authHeaders() }
  );
  check(res, { "task enqueue <500": (r) => r.status < 500 });
  sleep(1);
}
