/** PC bridge job polling — preserves Hub devices/jobs contracts. */
import * as vscode from "vscode";
import { api, cfg, token } from "./api";
import { isBridgeBusy, markBridgeBusy, setBridgeBusyListener } from "./bridgeBusy";
import { currentDeviceMeta, runLocalTool, type ChatPoster } from "./localTools";
import { sanitizeOutboundText } from "./messages";

/** Extension ↔ Hub device job protocol (bump when job payload shape changes). */
export const BRIDGE_PROTOCOL_VERSION = 1;

const POLL_IDLE_MS = 1200;
const POLL_BUSY_MS = 400;
const POLL_DRAIN_N = 5;

let pollTimer: NodeJS.Timeout | undefined;
let polling = false;
let chatRef: ChatPoster | undefined;
let extensionPath: string | undefined;
let onStatus: ((online: boolean, detail: string) => void) | undefined;

export function setBridgeChat(chat: ChatPoster | undefined) {
  chatRef = chat;
}

export function setBridgeExtensionPath(p: string) {
  extensionPath = p;
}

export function setBridgeStatusListener(fn: (online: boolean, detail: string) => void) {
  onStatus = fn;
}

async function processOneJob(job: {
  id: string;
  tool?: string;
  args?: Record<string, unknown>;
}): Promise<void> {
  const toolName = String(job.tool || "?");
  const toolId = String(job.id);
  const started = Date.now();
  // Reject unknown tools (protocol allowlist)
  const allowed = new Set([
    "local_read",
    "local_write",
    "local_list",
    "local_run",
    "local_exec",
    "local_ops_catalog",
    "local_grep",
    "local_glob",
    "local_tree",
    "local_apply_patch",
    "local_staging_apply",
    "local_staging_discard",
    "local_staging_list",
    "device_deliver",
  ]);
  if (!allowed.has(toolName)) {
    await api("POST", `/api/v1/devices/jobs/${job.id}/result`, {
      ok: false,
      result: { ok: false, error: `unknown_tool:${toolName}`, protocol: BRIDGE_PROTOCOL_VERSION },
    });
    return;
  }
  const summaryOp =
    toolName === "local_exec"
      ? `op=${String((job.args || {}).op || "?")}`
      : JSON.stringify(job.args || {}).slice(0, 120);
  chatRef?.post({
    type: "tool",
    id: toolId,
    name: toolName,
    state: "running",
    summary: summaryOp,
  });
  let result: Record<string, unknown>;
  if (job.tool === "device_deliver") {
    const args = (job.args || {}) as Record<string, unknown>;
    const title = String(args.title || "AI Hub");
    const text = String(args.text || "");
    const dest = args.path ? String(args.path) : "";
    if (dest) {
      result = await runLocalTool("local_write", { path: dest, content: text }, { chat: chatRef, extensionPath });
    } else {
      result = { ok: true, delivered: true };
    }
    void vscode.window.showInformationMessage(
      `${title}: ${text.slice(0, 180)}${text.length > 180 ? "…" : ""}`
    );
    chatRef?.post({
      type: "system",
      text: sanitizeOutboundText(`📥 На устройство: ${title}\n${text.slice(0, 4000)}`),
    });
  } else {
    result = await runLocalTool(String(job.tool || ""), job.args || {}, {
      chat: chatRef,
      extensionPath,
    });
  }
  const ok = !!result.ok;
  const durationMs = Date.now() - started;
  const summary = ok
    ? JSON.stringify(result).slice(0, 240)
    : String(result.error || JSON.stringify(result)).slice(0, 240);
  chatRef?.post({
    type: "tool",
    id: toolId,
    name: toolName,
    state: ok ? "success" : "failure",
    durationMs,
    summary: sanitizeOutboundText(summary),
  });
  await api("POST", `/api/v1/devices/jobs/${job.id}/result`, {
    ok,
    result,
  });
}

async function pollOnce() {
  if (polling || !token()) return;
  polling = true;
  let gotJob = false;
  try {
    for (let n = 0; n < POLL_DRAIN_N; n++) {
      const data = await api("POST", "/api/v1/devices/jobs/poll", {
        device: {
          ...currentDeviceMeta(extensionPath),
          bridge_protocol: BRIDGE_PROTOCOL_VERSION,
        },
      });
      const job = data?.job;
      if (!job?.id) break;
      gotJob = true;
      markBridgeBusy();
      await processOneJob(job);
    }
    if (onStatus) {
      const meta = currentDeviceMeta(extensionPath);
      onStatus(true, `${meta.os}/${meta.shell_kind}`);
    }
  } catch {
    onStatus?.(false, "hub offline / auth");
  } finally {
    polling = false;
    if (!gotJob && !isBridgeBusy()) {
      restartPollInterval();
    }
  }
}

function restartPollInterval() {
  if (!cfg().get<boolean>("pollJobs", true)) return;
  if (pollTimer) clearInterval(pollTimer);
  const ms = isBridgeBusy() ? POLL_BUSY_MS : POLL_IDLE_MS;
  pollTimer = setInterval(() => {
    void pollOnce();
  }, ms);
}

export function startPolling() {
  stopPolling();
  if (!cfg().get<boolean>("pollJobs", true)) return;
  setBridgeBusyListener(() => restartPollInterval());
  restartPollInterval();
  void pollOnce();
}

export function stopPolling() {
  if (pollTimer) clearInterval(pollTimer);
  pollTimer = undefined;
}

export function bridgeHeartbeat() {
  return api("POST", "/api/v1/devices/jobs/poll", {
    device: {
      ...currentDeviceMeta(extensionPath),
      bridge_protocol: BRIDGE_PROTOCOL_VERSION,
    },
  });
}
