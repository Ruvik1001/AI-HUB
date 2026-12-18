"use client";

import Link from "next/link";
import { Capabilities } from "../lib/capabilities";
import { t } from "../lib/i18n";
import { StatusBadge } from "./AppShell";

type UsageBits = {
  daily_spend?: number;
  daily_limit?: number;
  model?: string;
  project?: string;
  skills?: string[];
  tools?: string;
};

/** Visible workspace context: model/skills/tools/cost — not buried in sidebars. */
export default function ContextBar({
  caps,
  usage,
}: {
  caps?: Capabilities | null;
  usage?: UsageBits | null;
}) {
  const chat = caps?.features?.chat;
  const models = caps?.features?.models;
  const tasks = caps?.features?.tasks;
  const spend = usage?.daily_spend;
  const limit = usage?.daily_limit;
  const nearLimit =
    typeof spend === "number" && typeof limit === "number" && limit > 0 && spend / limit >= 0.8;

  return (
    <div className="context-bar panel" role="region" aria-label="Workspace context">
      <div className="row" style={{ gap: "0.5rem", justifyContent: "space-between" }}>
        <div className="row" style={{ gap: "0.5rem" }}>
          <span className="pill">
            Chat <StatusBadge status={chat?.status} />
          </span>
          <span className="pill" title={models?.detail || ""}>
            Models <StatusBadge status={models?.status} />
          </span>
          <span className="pill" title={tasks?.detail || ""}>
            Tasks <StatusBadge status={tasks?.status} />
          </span>
          {usage?.model && <span className="pill">model · {usage.model}</span>}
          {usage?.project && <span className="pill">project · {usage.project}</span>}
          {usage?.skills && usage.skills.length > 0 && (
            <span className="pill">skills · {usage.skills.slice(0, 3).join(", ")}</span>
          )}
          {usage?.tools && <span className="pill">tools · {usage.tools}</span>}
        </div>
        <div className="row">
          {typeof spend === "number" && (
            <span className={`pill${nearLimit ? " operator" : ""}`} title={nearLimit ? t("budget_warn") : ""}>
              ${spend.toFixed(4)}
              {typeof limit === "number" ? ` / $${limit}` : ""} today
            </span>
          )}
          <Link href="/usage" className="muted" style={{ fontSize: 13 }}>
            Usage
          </Link>
        </div>
      </div>
      <p className="muted" style={{ margin: "0.45rem 0 0", fontSize: 12 }}>
        {t("chat_vs_task")} · {t("capability_source")}
      </p>
    </div>
  );
}
