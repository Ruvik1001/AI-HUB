"use client";

import { useEffect, useState } from "react";
import AppShell from "../../components/AppShell";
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
    <AppShell title="Settings" subtitle={me ? `${me.email} · ${me.role}` : "Workspace controls"}>
      {error && <p style={{ color: "var(--danger)" }}>{error}</p>}
      <div className="grid-cards">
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
