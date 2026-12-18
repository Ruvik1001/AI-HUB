"use client";

import { useCallback, useEffect, useState } from "react";
import AppShell, { StatusBadge } from "../../components/AppShell";
import { featureStatus, fetchCapabilities } from "../../lib/capabilities";
import { api, getToken } from "../../lib/api";

type Server = {
  id: string;
  name: string;
  transport: string;
  transport_features?: {
    session_reuse?: boolean;
    legacy_compat_only?: boolean;
    sandbox_required_in_prod?: boolean;
  };
  sdk_version?: string;
  enabled?: boolean;
  status?: string;
  protocol_version?: string | null;
  tool_count?: number;
  health?: { status?: string; latency_ms?: number; error?: string; message?: string } | null;
  config?: Record<string, unknown>;
};

type PlatformCaps = {
  status?: string;
  ga_claim?: boolean;
  sdk?: { pinned?: string };
  transports?: Record<string, { supported?: boolean; legacy_compat_only?: boolean }>;
};

type CatalogTool = {
  id: string;
  display_name: string;
  description: string;
  risk: string;
  server_name?: string;
};

export default function McpPage() {
  const [servers, setServers] = useState<Server[]>([]);
  const [templates, setTemplates] = useState<unknown[]>([]);
  const [catalog, setCatalog] = useState<CatalogTool[]>([]);
  const [selected, setSelected] = useState<Server | null>(null);
  const [tools, setTools] = useState<unknown[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [name, setName] = useState("echo");
  const [transport, setTransport] = useState("memory");
  const [platform, setPlatform] = useState<PlatformCaps | null>(null);
  const [capStatus, setCapStatus] = useState("unavailable");

  const refresh = useCallback(async () => {
    if (!getToken()) {
      setError("Sign in from Home first");
      return;
    }
    const [s, t, c, caps, product] = await Promise.all([
      api<Server[]>("/api/v1/mcp/servers?include_disabled=true"),
      api<unknown[]>("/api/v1/mcp/templates"),
      api<{ tools: CatalogTool[] }>("/api/v1/mcp/catalog"),
      api<PlatformCaps>("/api/v1/mcp/capabilities"),
      fetchCapabilities().catch(() => null),
    ]);
    setServers(s);
    setTemplates(t);
    setCatalog(c.tools || []);
    setPlatform(caps);
    setCapStatus(featureStatus(product, "mcp"));
    setError(null);
  }, []);

  useEffect(() => {
    refresh().catch((e) => setError(String(e.message || e)));
  }, [refresh]);

  async function registerEcho() {
    setBusy(true);
    try {
      await api("/api/v1/mcp/servers", {
        method: "POST",
        body: JSON.stringify({
          name,
          transport,
          config:
            transport === "memory"
              ? { fixture: "echo", enabled_runtime: true }
              : { enabled_runtime: false },
        }),
      });
      await refresh();
    } catch (e: unknown) {
      setError(String((e as Error).message || e));
    } finally {
      setBusy(false);
    }
  }

  async function discover(id: string) {
    setBusy(true);
    try {
      await api(`/api/v1/mcp/servers/${id}/discover`, { method: "POST", body: "{}" });
      const detail = await api<{ tools: unknown[] }>(`/api/v1/mcp/servers/${id}/tools`);
      setTools(detail.tools || []);
      await refresh();
    } catch (e: unknown) {
      setError(String((e as Error).message || e));
    } finally {
      setBusy(false);
    }
  }

  async function grantAll(id: string) {
    setBusy(true);
    try {
      await api("/api/v1/mcp/grants", {
        method: "POST",
        body: JSON.stringify({ server_id: id, role: "owner", tool_allow: ["*"], tool_deny: [] }),
      });
      await refresh();
    } catch (e: unknown) {
      setError(String((e as Error).message || e));
    } finally {
      setBusy(false);
    }
  }

  async function toggle(id: string, enabled: boolean) {
    setBusy(true);
    try {
      await api(`/api/v1/mcp/servers/${id}`, {
        method: "PATCH",
        body: JSON.stringify({ enabled }),
      });
      await refresh();
    } catch (e: unknown) {
      setError(String((e as Error).message || e));
    } finally {
      setBusy(false);
    }
  }

  async function remove(id: string) {
    setBusy(true);
    try {
      await api(`/api/v1/mcp/servers/${id}`, { method: "DELETE" });
      if (selected?.id === id) setSelected(null);
      await refresh();
    } catch (e: unknown) {
      setError(String((e as Error).message || e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <AppShell
      title="Tools · MCP"
      subtitle="SDK v2 — discover, grant, then tools appear in Agent chat"
      actions={<StatusBadge status={capStatus} />}
    >
      {error && <p style={{ color: "var(--danger)" }}>{error}</p>}
      <p className="muted">
        Secrets are never shown after save. Deny overrides allow. Chat only receives granted tools
        (namespaced <code>mcp.server.tool</code>).
        {platform?.sdk?.pinned ? (
          <>
            {" "}
            SDK <code>{platform.sdk.pinned}</code>
            {platform.ga_claim ? "" : " — status beta, not MCP GA"}.
            Transports: STDIO (sandboxed), Streamable HTTP; SSE legacy-only.
          </>
        ) : null}
      </p>

      <h2 style={{ fontSize: "1rem" }}>Add server</h2>
      <div className="panel stack" style={{ maxWidth: 480 }}>
        <label>
          Name{" "}
          <input value={name} onChange={(e) => setName(e.target.value)} disabled={busy} />
        </label>
        <label>
          Transport{" "}
          <select value={transport} onChange={(e) => setTransport(e.target.value)} disabled={busy}>
            <option value="memory">memory (echo fixture)</option>
            <option value="stdio">stdio</option>
            <option value="http">streamable HTTP</option>
            <option value="sse">SSE (legacy)</option>
          </select>
        </label>
        <button type="button" onClick={registerEcho} disabled={busy}>
          Register
        </button>
      </div>

      <h2 style={{ fontSize: "1rem", marginTop: "1.25rem" }}>Registered servers</h2>
      <div className="grid-cards">
        {servers.map((s) => (
          <div key={s.id} className="panel stack">
            <strong>{s.name}</strong>
            <span className="pill">{s.transport}</span>
            {s.transport_features?.legacy_compat_only ? (
              <span className="pill">legacy</span>
            ) : null}
            {s.transport_features?.session_reuse ? (
              <span className="muted" style={{ fontSize: 11 }}>
                session reuse
              </span>
            ) : null}
            <span className="muted" style={{ fontSize: 12 }}>
              {s.status || "unknown"}
              {s.sdk_version ? ` · sdk ${s.sdk_version}` : ""}
              {s.protocol_version ? ` · ${s.protocol_version}` : ""}
              {typeof s.tool_count === "number" ? ` · ${s.tool_count} tools` : ""}
            </span>
            {s.health?.latency_ms != null && (
              <span className="muted" style={{ fontSize: 12 }}>
                last discover {s.health.latency_ms}ms
              </span>
            )}
            {s.health?.error && (
              <span style={{ color: "var(--danger)", fontSize: 12 }}>
                {s.health.error}: {s.health.message}
              </span>
            )}
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
              <button type="button" disabled={busy} onClick={() => { setSelected(s); discover(s.id); }}>
                Discover
              </button>
              <button type="button" disabled={busy} onClick={() => grantAll(s.id)}>
                Grant * (owner)
              </button>
              <button type="button" disabled={busy} onClick={() => toggle(s.id, !s.enabled)}>
                {s.enabled ? "Disable" : "Enable"}
              </button>
              <button type="button" disabled={busy} onClick={() => remove(s.id)}>
                Delete
              </button>
            </div>
          </div>
        ))}
        {servers.length === 0 && <p className="empty">No MCP servers registered</p>}
      </div>

      {selected && (
        <>
          <h2 style={{ fontSize: "1rem", marginTop: "1.25rem" }}>
            Discovered on {selected.name}
          </h2>
          <pre className="panel" style={{ whiteSpace: "pre-wrap", fontFamily: "var(--mono)", fontSize: 12 }}>
            {JSON.stringify(tools, null, 2)}
          </pre>
        </>
      )}

      <h2 style={{ fontSize: "1rem", marginTop: "1.25rem" }}>Granted catalog (chat tool set)</h2>
      <div className="grid-cards">
        {catalog.map((t) => (
          <div key={t.id} className="panel stack">
            <strong style={{ fontFamily: "var(--mono)", fontSize: 12 }}>{t.id}</strong>
            <span className="pill">{t.risk}</span>
            <span className="muted" style={{ fontSize: 12 }}>{t.description}</span>
          </div>
        ))}
        {catalog.length === 0 && (
          <p className="empty">No granted tools — discover + grant a server first</p>
        )}
      </div>

      <h2 style={{ fontSize: "1rem", marginTop: "1.25rem" }}>Templates</h2>
      <pre className="panel" style={{ whiteSpace: "pre-wrap", fontFamily: "var(--mono)", fontSize: 12 }}>
        {JSON.stringify(templates, null, 2)}
      </pre>
    </AppShell>
  );
}
