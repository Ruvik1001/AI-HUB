"use client";

import { FormEvent } from "react";
import { t } from "../lib/i18n";
import { useLocale } from "../lib/useLocale";

export default function LoginScreen({
  email,
  password,
  error,
  onEmail,
  onPassword,
  onSubmit,
  allowRegister = true,
  extra,
}: {
  email: string;
  password: string;
  error?: string;
  onEmail: (value: string) => void;
  onPassword: (value: string) => void;
  onSubmit: (e: FormEvent, kind: "login" | "register") => void;
  allowRegister?: boolean;
  extra?: string;
}) {
  const locale = useLocale();

  return (
    <main className="login-screen">
      <form className="panel login-card stack" onSubmit={(e) => onSubmit(e, "login")}>
        <div className="login-brand">
          <div className="login-logo" aria-hidden="true">
            AH
          </div>
          <div>
            <h1>AI Hub</h1>
            <p className="lead">{t("login_lead", locale)}</p>
          </div>
        </div>
        <label className="stack" htmlFor="login-email">
          <span className="muted">{t("email", locale)}</span>
          <input
            id="login-email"
            name="email"
            autoComplete="username"
            value={email}
            onChange={(e) => onEmail(e.target.value)}
          />
        </label>
        <label className="stack" htmlFor="login-password">
          <span className="muted">{t("password", locale)}</span>
          <input
            id="login-password"
            name="password"
            type="password"
            autoComplete="current-password"
            value={password}
            onChange={(e) => onPassword(e.target.value)}
          />
        </label>
        {error && (
          <p style={{ color: "var(--danger)", margin: 0 }} role="alert">
            {error}
          </p>
        )}
        <div className="row">
          <button type="submit">{t("sign_in", locale)}</button>
          {allowRegister && (
            <button type="button" className="secondary" onClick={(e) => onSubmit(e as unknown as FormEvent, "register")}>
              {t("register", locale)}
            </button>
          )}
        </div>
        <p className="muted" style={{ margin: 0, fontSize: 13 }}>
          {extra || t("login_hint", locale)}
        </p>
      </form>
    </main>
  );
}
