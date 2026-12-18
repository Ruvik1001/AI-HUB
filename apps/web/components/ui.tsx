"use client";

import { ReactNode } from "react";
import Link from "next/link";
import { parseApiError } from "../lib/errors";
import { t } from "../lib/i18n";

export function LoadingState({ label }: { label?: string }) {
  return (
    <p className="muted" role="status" aria-live="polite">
      {label || t("loading")}
    </p>
  );
}

export function EmptyState({
  title,
  hint,
  action,
}: {
  title?: string;
  hint?: string;
  action?: ReactNode;
}) {
  return (
    <div className="empty panel" role="status">
      <strong>{title || t("empty_default")}</strong>
      {hint && <p className="muted" style={{ margin: "0.5rem 0 0" }}>{hint}</p>}
      {action && <div style={{ marginTop: "0.75rem" }}>{action}</div>}
    </div>
  );
}

export function ErrorPanel({
  error,
  onRetry,
}: {
  error: unknown;
  onRetry?: () => void;
}) {
  if (!error) return null;
  const parsed = parseApiError(error);
  return (
    <div className="panel error-panel" role="alert" aria-live="assertive">
      <strong>{t("error_title")}</strong>
      <p style={{ margin: "0.35rem 0", color: "var(--danger)" }}>{parsed.message}</p>
      <p className="muted" style={{ margin: 0, fontSize: 13 }}>
        {parsed.recovery || t("error_recovery")}
      </p>
      {parsed.correlationId && (
        <p className="muted" style={{ margin: "0.35rem 0 0", fontSize: 12, fontFamily: "var(--mono)" }}>
          correlation: {parsed.correlationId}
        </p>
      )}
      <div className="row" style={{ marginTop: "0.75rem" }}>
        {onRetry && (
          <button type="button" className="secondary" onClick={onRetry}>
            {t("retry")}
          </button>
        )}
        <Link href="/setup" className="nav-link" style={{ border: "1px solid var(--line)" }}>
          {t("nav_setup")}
        </Link>
      </div>
    </div>
  );
}

export function AuthRequired() {
  return (
    <EmptyState
      title="Sign in required"
      hint="Open Home to sign in, then return here."
      action={
        <Link href="/" className="nav-link" style={{ border: "1px solid var(--line)", display: "inline-block" }}>
          {t("nav_home")}
        </Link>
      }
    />
  );
}
