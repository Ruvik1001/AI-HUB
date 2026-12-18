/** Parse API error bodies into operator-facing recovery hints (no silent green). */

export type ParsedError = {
  message: string;
  recovery: string;
  correlationId?: string;
};

export function parseApiError(err: unknown): ParsedError {
  const raw = err instanceof Error ? err.message : String(err || "Unknown error");
  let message = raw;
  let correlationId: string | undefined;
  try {
    const j = JSON.parse(raw);
    if (j?.detail) {
      if (typeof j.detail === "string") message = j.detail;
      else if (j.detail?.message) message = String(j.detail.message);
      else message = JSON.stringify(j.detail).slice(0, 400);
      correlationId = j.detail?.trace_id || j.detail?.correlation_id || j.trace_id;
    } else if (j?.message) {
      message = String(j.message);
      correlationId = j.trace_id || j.correlation_id;
    }
  } catch {
    /* plain text */
  }

  const lower = message.toLowerCase();
  let recovery = "Retry the action. If it persists, open Setup and check Hub health.";
  if (lower.includes("budget") || lower.includes("limit")) {
    recovery = "Budget hard-stop is deterministic. Raise limits in Hub config or wait for the next window. See Usage.";
  } else if (lower.includes("unauthorized") || lower.includes("401") || lower.includes("not authenticated")) {
    recovery = "Sign in again from Home. Your session token may have expired.";
  } else if (lower.includes("redis") || lower.includes("queue")) {
    recovery = "Tasks need Redis + worker. Check Setup → Storage / queue and Hub health.";
  } else if (lower.includes("provider") || lower.includes("llm") || lower.includes("model")) {
    recovery = "Connect a provider key (env) or enable LLM_MOCK=1 for lab only. Open Models / Setup.";
  } else if (lower.includes("forbidden") || lower.includes("deny") || lower.includes("grant")) {
    recovery = "Permission denied. Review MCP grants, role, or operator mode under Settings / Tools.";
  } else if (lower.includes("timeout")) {
    recovery = "Timed out. Retry; if a Task is running, open Tasks to cancel or wait.";
  }

  return { message: message.slice(0, 800), recovery, correlationId };
}
