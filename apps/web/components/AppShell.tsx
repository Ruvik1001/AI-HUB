"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { ReactNode, useEffect, useState } from "react";
import { Locale, getLocale, setLocale, t, MsgKey } from "../lib/i18n";

const NAV: { href: string; key: MsgKey }[] = [
  { href: "/", key: "nav_home" },
  { href: "/setup", key: "nav_setup" },
  { href: "/chat", key: "nav_chat" },
  { href: "/projects", key: "nav_projects" },
  { href: "/tasks", key: "nav_tasks" },
  { href: "/agents", key: "nav_agents" },
  { href: "/skills", key: "nav_skills" },
  { href: "/integrations", key: "nav_integrations" },
  { href: "/models", key: "nav_models" },
  { href: "/mcp", key: "nav_tools" },
  { href: "/usage", key: "nav_usage" },
  { href: "/settings", key: "nav_settings" },
];

export function StatusBadge({ status }: { status?: string }) {
  const s = (status || "unavailable").toLowerCase();
  const cls =
    s === "ready" || s === "ok"
      ? "badge badge-ready"
      : s === "beta"
        ? "badge badge-beta"
        : s === "experimental"
          ? "badge badge-experimental"
          : s === "degraded" || s === "config_required" || s === "unavailable"
            ? "badge badge-warn"
            : s === "disabled" || s === "error" || s === "unsupported"
              ? "badge badge-danger"
              : "badge";
  return (
    <span className={cls} title={s}>
      {s.replace(/_/g, " ")}
    </span>
  );
}

export default function AppShell({
  children,
  title,
  subtitle,
  actions,
}: {
  children: ReactNode;
  title?: string;
  subtitle?: string;
  actions?: ReactNode;
}) {
  const path = usePathname() || "/";
  const [locale, setLoc] = useState<Locale>("en");
  const [theme, setTheme] = useState<"dark" | "light">("dark");

  useEffect(() => {
    setLoc(getLocale());
    const saved = localStorage.getItem("aihub_theme");
    if (saved === "light" || saved === "dark") {
      setTheme(saved);
      document.documentElement.setAttribute("data-theme", saved);
    }
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      document.documentElement.setAttribute("data-reduced-motion", "1");
    }
  }, []);

  function toggleLocale() {
    const next: Locale = locale === "en" ? "ru" : "en";
    setLocale(next);
    setLoc(next);
  }

  function toggleTheme() {
    const next = theme === "dark" ? "light" : "dark";
    setTheme(next);
    localStorage.setItem("aihub_theme", next);
    document.documentElement.setAttribute("data-theme", next);
  }

  return (
    <div className="app-shell">
      <a href="#main-content" className="skip-link">
        {t("skip_main", locale)}
      </a>
      <aside className="app-nav panel" aria-label="Primary">
        <div className="brand">
          <div className="brand-mark">AI Hub</div>
          <div className="muted" style={{ fontSize: 12 }}>
            Factory
          </div>
        </div>
        <nav className="stack" style={{ gap: "0.35rem" }} aria-label="Main">
          {NAV.map((item) => {
            const active = item.href === "/" ? path === "/" : path.startsWith(item.href);
            return (
              <Link
                key={item.href}
                href={item.href}
                className={`nav-link${active ? " active" : ""}`}
                aria-current={active ? "page" : undefined}
              >
                {t(item.key, locale)}
              </Link>
            );
          })}
        </nav>
        <div className="row" style={{ marginTop: "auto", gap: "0.35rem" }}>
          <button type="button" className="secondary" onClick={toggleLocale} aria-label="Toggle language">
            {locale.toUpperCase()}
          </button>
          <button type="button" className="secondary" onClick={toggleTheme} aria-label="Toggle theme">
            {theme === "dark" ? "Light" : "Dark"}
          </button>
        </div>
      </aside>
      <div className="app-main">
        {(title || actions) && (
          <header className="app-header row" style={{ justifyContent: "space-between" }}>
            <div>
              {title && (
                <h1 style={{ margin: 0, fontSize: "1.45rem" }} id="page-title">
                  {title}
                </h1>
              )}
              {subtitle && (
                <p className="muted" style={{ margin: "0.25rem 0 0" }}>
                  {subtitle}
                </p>
              )}
            </div>
            {actions}
          </header>
        )}
        <main id="main-content" tabIndex={-1}>
          {children}
        </main>
      </div>
    </div>
  );
}
