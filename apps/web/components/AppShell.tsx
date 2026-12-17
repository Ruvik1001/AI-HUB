"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { ReactNode } from "react";

const NAV = [
  { href: "/", label: "Home" },
  { href: "/chat", label: "Chat" },
  { href: "/projects", label: "Projects" },
  { href: "/tasks", label: "Tasks" },
  { href: "/agents", label: "Agents" },
  { href: "/models", label: "Models" },
  { href: "/mcp", label: "Tools" },
  { href: "/usage", label: "Usage" },
  { href: "/settings", label: "Settings" },
];

export function StatusBadge({ status }: { status?: string }) {
  const s = (status || "unknown").toLowerCase();
  const cls =
    s === "ready" || s === "ok"
      ? "badge badge-ready"
      : s === "beta"
        ? "badge badge-beta"
        : s === "experimental"
          ? "badge badge-experimental"
          : s === "degraded" || s === "config_required"
            ? "badge badge-warn"
            : s === "disabled" || s === "error"
              ? "badge badge-danger"
              : "badge";
  return <span className={cls}>{s.replace(/_/g, " ")}</span>;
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
  return (
    <div className="app-shell">
      <aside className="app-nav panel">
        <div className="brand">
          <div className="brand-mark">AI Hub</div>
          <div className="muted" style={{ fontSize: 12 }}>
            Factory
          </div>
        </div>
        <nav className="stack" style={{ gap: "0.35rem" }}>
          {NAV.map((item) => {
            const active = item.href === "/" ? path === "/" : path.startsWith(item.href);
            return (
              <Link
                key={item.href}
                href={item.href}
                className={`nav-link${active ? " active" : ""}`}
              >
                {item.label}
              </Link>
            );
          })}
        </nav>
      </aside>
      <div className="app-main">
        {(title || actions) && (
          <header className="app-header row" style={{ justifyContent: "space-between" }}>
            <div>
              {title && <h1 style={{ margin: 0, fontSize: "1.45rem" }}>{title}</h1>}
              {subtitle && (
                <p className="muted" style={{ margin: "0.25rem 0 0" }}>
                  {subtitle}
                </p>
              )}
            </div>
            {actions}
          </header>
        )}
        {children}
      </div>
    </div>
  );
}
