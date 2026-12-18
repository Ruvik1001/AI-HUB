/**
 * Host ↔ webview message contracts.
 * Tokens/secrets must never appear in webview payloads.
 */

export const INBOUND_TYPES = [
  "ready",
  "refresh",
  "selectChat",
  "newChat",
  "rename",
  "invite",
  "deliver",
  "deleteChat",
  "archiveChat",
  "abort",
  "context",
  "setPrefs",
  "send",
  "slash",
  "usage",
  "operator",
  "acceptEdit",
  "rejectEdit",
  "acceptAllEdits",
  "rejectAllEdits",
  "rejectHunks",
  "switchMode",
  "openExternal",
  "openFile",
  "retryLast",
  "setAgent",
  "attachFile",
  "clearAttachment",
] as const;

export type InboundType = (typeof INBOUND_TYPES)[number];

export type InboundMessage = {
  type: InboundType;
  [key: string]: unknown;
};

const INBOUND_SET = new Set<string>(INBOUND_TYPES);

/** Validate webview → host message. Reject unknown types and oversized payloads. */
export function parseInbound(raw: unknown): InboundMessage | { error: string } {
  if (!raw || typeof raw !== "object") return { error: "not_object" };
  const msg = raw as Record<string, unknown>;
  const type = String(msg.type || "");
  if (!INBOUND_SET.has(type)) return { error: `unknown_type:${type}` };
  const json = JSON.stringify(msg);
  if (json.length > 200_000) return { error: "payload_too_large" };
  // Never accept token-like fields from webview
  for (const k of Object.keys(msg)) {
    if (/token|password|secret|authorization/i.test(k) && k !== "type") {
      return { error: `forbidden_field:${k}` };
    }
  }
  return msg as InboundMessage;
}

export type OutboundType =
  | "status"
  | "prefs"
  | "chats"
  | "showChats"
  | "conversation"
  | "conversationTitle"
  | "ready"
  | "user"
  | "assistant"
  | "system"
  | "trace"
  | "tool"
  | "pendingEdits"
  | "suggestMode"
  | "busy"
  | "bridge"
  | "auth"
  | "noop"
  | "showHelp"
  | "privacyPreview"
  | "agents"
  | "attachment";

export type ToolTracePayload = {
  type: "tool";
  id: string;
  name: string;
  state: "running" | "success" | "failure";
  durationMs?: number;
  summary?: string;
};

/** Strip secrets before posting to webview. */
export function sanitizeOutboundText(text: string): string {
  let t = text || "";
  t = t.replace(/Bearer\s+[A-Za-z0-9._\-]+/gi, "Bearer ***");
  t = t.replace(/access[_-]?token["\s:=]+[A-Za-z0-9._\-]+/gi, "access_token=***");
  t = t.replace(/refresh[_-]?token["\s:=]+[A-Za-z0-9._\-]+/gi, "refresh_token=***");
  t = t.replace(/password["\s:=]+\S+/gi, "password=***");
  return t;
}
