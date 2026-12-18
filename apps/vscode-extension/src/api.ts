import * as vscode from "vscode";

const SECRET_ACCESS = "aihub.accessToken";
const SECRET_REFRESH = "aihub.refreshToken";

let secrets: vscode.SecretStorage | undefined;
let cachedAccess = "";
let cachedRefresh = "";
let refreshInFlight: Promise<boolean> | null = null;

export function cfg() {
  return vscode.workspace.getConfiguration("aihub");
}

export function apiUrl(): string {
  return (cfg().get<string>("apiUrl") || "http://localhost:8000").replace(/\/$/, "");
}

export function token(): string {
  return cachedAccess || cfg().get<string>("token") || "";
}

export function hasRefresh(): boolean {
  return Boolean(cachedRefresh);
}

export function initAuth(context: vscode.ExtensionContext) {
  secrets = context.secrets;
}

/** Load tokens from SecretStorage (and migrate legacy aihub.token once). */
export async function loadStoredAuth(): Promise<void> {
  if (!secrets) return;
  const fromSecret = (await secrets.get(SECRET_ACCESS)) || "";
  const refresh = (await secrets.get(SECRET_REFRESH)) || "";
  const legacy = cfg().get<string>("token") || "";
  const legacyRefresh = cfg().get<string>("refreshToken") || "";
  cachedAccess = fromSecret || legacy;
  cachedRefresh = refresh || legacyRefresh;
  if ((legacy || legacyRefresh) && secrets) {
    if (legacy && !fromSecret) await secrets.store(SECRET_ACCESS, legacy);
    if (legacyRefresh && !refresh) await secrets.store(SECRET_REFRESH, legacyRefresh);
    // Clear plaintext copies once migrated into SecretStorage
    if (legacy) await cfg().update("token", "", vscode.ConfigurationTarget.Global);
    if (legacyRefresh) await cfg().update("refreshToken", "", vscode.ConfigurationTarget.Global);
  }
}

export async function saveTokens(access: string, refresh: string): Promise<void> {
  cachedAccess = access;
  cachedRefresh = refresh;
  if (secrets) {
    await secrets.store(SECRET_ACCESS, access);
    await secrets.store(SECRET_REFRESH, refresh);
  }
  // Drop plaintext settings copy once we have SecretStorage
  if (cfg().get<string>("token")) {
    await cfg().update("token", "", vscode.ConfigurationTarget.Global);
  }
}

export async function clearTokens(): Promise<void> {
  cachedAccess = "";
  cachedRefresh = "";
  if (secrets) {
    await secrets.delete(SECRET_ACCESS);
    await secrets.delete(SECRET_REFRESH);
  }
  await cfg().update("token", "", vscode.ConfigurationTarget.Global);
}

export function ensureToken(): boolean {
  if (token()) return true;
  void vscode.window
    .showErrorMessage("AI Hub: войдите командой «AI Hub: Login»", "Login")
    .then((pick) => {
      if (pick === "Login") void vscode.commands.executeCommand("aihub.login");
    });
  return false;
}

export async function loginWithPassword(email: string, password: string): Promise<TokenPair> {
  const res = await fetch(`${apiUrl()}/api/v1/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password }),
  });
  const data = (await res.json().catch(() => ({}))) as Record<string, unknown>;
  if (!res.ok) {
    throw new Error(String(data.detail || res.statusText || `HTTP ${res.status}`));
  }
  const access = String(data.access_token || "");
  const refresh = String(data.refresh_token || "");
  if (!access || !refresh) {
    throw new Error("Login response missing tokens");
  }
  await saveTokens(access, refresh);
  return {
    access_token: access,
    refresh_token: refresh,
    hub_id: String(data.hub_id || ""),
    role: String(data.role || ""),
  };
}

/** Import owner-issued access+refresh (no password). */
export async function importTokenPair(access: string, refresh: string): Promise<void> {
  const a = access.trim();
  const r = refresh.trim();
  if (!a || !r) throw new Error("Нужны access и refresh");
  await saveTokens(a, r);
  const ok = await tryRefresh();
  if (!ok) {
    // refresh may already be fresh; verify access via /me
    const res = await fetch(`${apiUrl()}/api/v1/me`, {
      headers: { Authorization: `Bearer ${token()}` },
    });
    if (!res.ok) throw new Error("Токены не приняты API");
  }
}

export async function tryRefresh(): Promise<boolean> {
  if (!cachedRefresh) return false;
  if (refreshInFlight) return refreshInFlight;
  refreshInFlight = (async () => {
    try {
      const res = await fetch(`${apiUrl()}/api/v1/auth/refresh`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ refresh_token: cachedRefresh }),
      });
      const data = (await res.json().catch(() => ({}))) as Record<string, unknown>;
      if (!res.ok) {
        return false;
      }
      const access = String(data.access_token || "");
      const refresh = String(data.refresh_token || "");
      if (!access || !refresh) return false;
      await saveTokens(access, refresh);
      return true;
    } catch {
      return false;
    } finally {
      refreshInFlight = null;
    }
  })();
  return refreshInFlight;
}

async function rawFetch(
  method: string,
  pathName: string,
  body?: unknown,
  signal?: AbortSignal
): Promise<Response> {
  return fetch(`${apiUrl()}${pathName}`, {
    method,
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${token()}`,
    },
    body: body === undefined ? undefined : JSON.stringify(body),
    signal,
  });
}

export async function api(
  method: string,
  pathName: string,
  body?: unknown,
  opts?: { signal?: AbortSignal }
): Promise<any> {
  let res = await rawFetch(method, pathName, body, opts?.signal);
  if (res.status === 401 && cachedRefresh) {
    const ok = await tryRefresh();
    if (ok) {
      res = await rawFetch(method, pathName, body, opts?.signal);
    }
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    if (res.status === 401) {
      throw new Error("Сессия истекла — выполните «AI Hub: Login»");
    }
    throw new Error((data as any).detail || res.statusText || `HTTP ${res.status}`);
  }
  return data;
}

export type TokenPair = {
  access_token: string;
  refresh_token: string;
  hub_id: string;
  role: string;
};
