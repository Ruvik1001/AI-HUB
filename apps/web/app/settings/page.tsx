"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import AppShell, { StatusBadge } from "../../components/AppShell";
import { ErrorPanel } from "../../components/ui";
import { featureStatus, fetchCapabilities, Capabilities } from "../../lib/capabilities";
import { api, getToken } from "../../lib/api";

export default function SettingsPage() {
  const [me, setMe] = useState<{ email: string; role: string; operator_mode_enabled?: boolean } | null>(null);
  const [password, setPassword] = useState("");
  const [tgCode, setTgCode] = useState<string | null>(null);
  const [tgHint, setTgHint] = useState("");
  const [adminEmail, setAdminEmail] = useState("");
  const [adminPassword, setAdminPassword] = useState("");
  const [adminOut, setAdminOut] = useState("");
  const [error, setError] = useState("");
  const [operatorOn, setOperatorOn] = useState(false);
  const [health, setHealth] = useState<Record<string, unknown> | null>(null);
  const [caps, setCaps] = useState<Capabilities | null>(null);

  useEffect(() => {
    if (!getToken()) {
      setError("Sign in from Home first");
      return;
    }
    api<{ email: string; role: string; operator_mode_enabled?: boolean }>("/api/v1/me")
      .then((u) => {
        setMe(u);
        setOperatorOn(!!u.operator_mode_enabled);
      })
      .catch((e) => setError(String(e)));
    fetch("/health")
      .then((r) => r.json())
      .then(setHealth)
      .catch(() => null);
    fetchCapabilities()
      .then(setCaps)
      .catch(() => null);
  }, []);

  const isAdmin = me?.role === "owner" || me?.role === "admin";

  async function toggleOperator() {
    setError("");
    try {
      if (operatorOn) {
        await api("/api/v1/operator/disable", { method: "POST" });
        setOperatorOn(false);
      } else {
        await api("/api/v1/operator/enable", {
          method: "POST",
          json: { password, ttl_minutes: 60 },
        });
        setOperatorOn(true);
      }
    } catch (e) {
      setError(String(e));
    }
  }

  async function getTelegramLinkCode() {
    setError("");
    try {
      const res = await api<{ code: string; expires_hint?: string }>(
        "/api/v1/channels/telegram/link-code",
        { method: "POST" }
      );
      setTgCode(res.code);
      setTgHint(res.expires_hint || "15m");
    } catch (e) {
      setError(String(e));
    }
  }

  async function adminInvite() {
    setError("");
    setAdminOut("");
    try {
      const res = await api<{
        email: string;
        password: string;
        role: string;
        link_code?: string;
        link_expires_hint?: string;
      }>("/api/v1/users/invite", {
        method: "POST",
        json: {
          email: adminEmail.trim(),
          password: adminPassword.trim() || null,
          role: "member",
          with_link: true,
        },
      });
      setAdminOut(
        `OK ${res.email}\npass: ${res.password}\nrole: ${res.role}` +
          (res.link_code ? `\n/link ${res.link_code} (~${res.link_expires_hint || "15m"})` : "")
      );
      setAdminPassword("");
    } catch (e) {
      setError(String(e));
    }
  }

  return (
    <AppShell
      title="Settings"
      subtitle={me ? `${me.email} · ${me.role}` : "Workspace controls"}
      actions={<StatusBadge status={featureStatus(caps, "operator")} />}
    >
      {error && <ErrorPanel error={error} />}
      <div className="grid-cards">
        <div className="panel stack">
          <strong>Security & access</strong>
          <p className="muted" style={{ margin: 0, fontSize: 13 }}>
            Users/roles: invite below (admin). Sessions: JWT in browser localStorage (sign out clears).
            API tokens / data retention / export-delete UIs are <strong>not shipped</strong> — use API/docs; do not claim ready.
          </p>
          <ul className="muted" style={{ margin: 0, paddingLeft: "1.1rem", fontSize: 13 }}>
            <li>
              MCP grants → <Link href="/mcp">Tools</Link>
            </li>
            <li>
              Sandbox profile → capability{" "}
              <StatusBadge status={featureStatus(caps, "sandbox")} />
            </li>
            <li>
              Audit: server-side write_audit; no web audit browser yet
            </li>
            <li>
              Budgets → <Link href="/usage">Usage</Link> (hard stops are server-enforced)
            </li>
          </ul>
        </div>
        <div className="panel stack">
          <strong>Hub health</strong>
          <pre style={{ margin: 0, fontSize: 12, whiteSpace: "pre-wrap", fontFamily: "var(--mono)" }}>
            {health ? JSON.stringify(health, null, 2) : "Loading…"}
          </pre>
        </div>
        <div className="panel stack">
          <strong>Telegram link</strong>
          <p className="muted" style={{ margin: 0, fontSize: 13 }}>
            Requires <code>TELEGRAM_BOT_TOKEN</code> on the server. Then send <code>/link CODE</code> to the bot.
          </p>
          <button type="button" onClick={() => void getTelegramLinkCode()}>
            Get link code
          </button>
          {tgCode && (
            <div className="panel" style={{ background: "#0e1626", fontFamily: "var(--mono)", fontSize: 18 }}>
              <div className="muted" style={{ fontSize: 12 }}>code (~{tgHint})</div>
              <div style={{ userSelect: "all" }}>{tgCode}</div>
            </div>
          )}
        </div>
        <div className="panel stack">
          <strong>Operator Mode</strong>
          <p className="muted" style={{ margin: 0, fontSize: 13 }}>
            Enables structured SSH tools for eligible roles. Password confirms enable. Default policy remains DENY.
          </p>
          <input
            type="password"
            placeholder="Account password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
          <button type="button" className="secondary" onClick={() => void toggleOperator()}>
            {operatorOn ? "Disable" : "Enable (60m)"}
          </button>
        </div>
        {isAdmin && (
          <div className="panel stack">
            <strong>Invite user</strong>
            <input placeholder="email" value={adminEmail} onChange={(e) => setAdminEmail(e.target.value)} />
            <input
              type="password"
              placeholder="password (optional)"
              value={adminPassword}
              onChange={(e) => setAdminPassword(e.target.value)}
            />
            <button type="button" onClick={() => void adminInvite()}>
              Invite member
            </button>
            {adminOut && (
              <pre style={{ margin: 0, fontSize: 11, whiteSpace: "pre-wrap", fontFamily: "var(--mono)" }}>
                {adminOut}
              </pre>
            )}
          </div>
        )}
      </div>
    </AppShell>
  );
}
