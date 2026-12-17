import * as vscode from "vscode";

export function cfg() {
  return vscode.workspace.getConfiguration("aihub");
}

export function apiUrl(): string {
  return (cfg().get<string>("apiUrl") || "http://localhost:8000").replace(/\/$/, "");
}

export function token(): string {
  return cfg().get<string>("token") || "";
}

export function ensureToken(): boolean {
  if (token()) return true;
  void vscode.window.showErrorMessage("Set aihub.token in Settings (JWT from Web login).");
  return false;
}

export async function api(method: string, pathName: string, body?: unknown): Promise<any> {
  const res = await fetch(`${apiUrl()}${pathName}`, {
    method,
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${token()}`,
    },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error((data as any).detail || res.statusText || `HTTP ${res.status}`);
  }
  return data;
}
