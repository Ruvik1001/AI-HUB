import * as fs from "fs";
import * as path from "path";
import * as vscode from "vscode";
import { localApplyPatch } from "./applyPatch";
import {
  checkpointBeforeWrite,
  listPendingEdits,
  publicEdit,
  recordEdit,
} from "./editReview";
import { localGlob, localGrep, localTree } from "./localSearch";
import { resolveInWorkspace } from "./paths";
import { deviceMeta, runShellCommand, type ShellPref } from "./shell";
import { extensionVersion } from "./version";

export type ChatPoster = { post: (payload: Record<string, unknown>) => void };

function workspaceRoot(): string | undefined {
  return vscode.workspace.workspaceFolders?.[0]?.uri.fsPath;
}

function shellPref(): ShellPref {
  return (
    (vscode.workspace.getConfiguration("aihub").get<string>("shell") as ShellPref) || "auto"
  );
}

export function currentDeviceMeta(extensionPath?: string) {
  return deviceMeta(workspaceRoot(), shellPref(), extensionVersion(extensionPath));
}

function resolveSafe(p: string): string {
  const root = workspaceRoot();
  if (!root) throw new Error("No workspace folder");
  return resolveInWorkspace(p, root);
}

export function pushPendingEdits(chat?: ChatPoster) {
  if (!chat) return;
  chat.post({ type: "pendingEdits", edits: listPendingEdits().map(publicEdit) });
}

export async function runLocalTool(
  tool: string,
  args: Record<string, unknown>,
  opts?: { chat?: ChatPoster; extensionPath?: string }
): Promise<Record<string, unknown>> {
  const root = workspaceRoot() || "";
  const meta = currentDeviceMeta(opts?.extensionPath);
  try {
    if (tool === "local_list") {
      const dir = resolveSafe(String(args.path || "."));
      const entries = fs.readdirSync(dir, { withFileTypes: true }).slice(0, 200);
      return {
        ok: true,
        path: dir,
        os: meta.os,
        entries: entries.map((e) => ({ name: e.name, dir: e.isDirectory() })),
      };
    }
    if (tool === "local_read") {
      const filePath = resolveSafe(String(args.path || ""));
      const maxChars = Number(args.max_chars || 12000);
      const text = fs.readFileSync(filePath, "utf8");
      return {
        ok: true,
        path: filePath,
        os: meta.os,
        text: text.slice(0, maxChars) + (text.length > maxChars ? "…[truncated]" : ""),
        chars: text.length,
      };
    }
    if (tool === "local_grep") return { ...localGrep(root, args), os: meta.os };
    if (tool === "local_glob") return { ...localGlob(root, args), os: meta.os };
    if (tool === "local_tree") return { ...localTree(root, args), os: meta.os };
    if (tool === "local_write") {
      const filePath = resolveSafe(String(args.path || ""));
      const content = String(args.content ?? "");
      const cp = checkpointBeforeWrite(filePath, root);
      fs.mkdirSync(path.dirname(filePath), { recursive: true });
      fs.writeFileSync(filePath, content, "utf8");
      const edit = recordEdit({
        absPath: filePath,
        root,
        before: cp.before,
        after: content,
        created: cp.created,
      });
      pushPendingEdits(opts?.chat);
      return {
        ok: true,
        path: filePath,
        os: meta.os,
        bytes: Buffer.byteLength(content, "utf8"),
        edit_id: edit.id,
        reviewable: true,
      };
    }
    if (tool === "local_apply_patch") {
      const filePath = resolveSafe(String(args.path || ""));
      const cp = checkpointBeforeWrite(filePath, root);
      const result = localApplyPatch(root, args);
      if (!result.ok) return { ...result, os: meta.os };
      const after = result.after ?? fs.readFileSync(filePath, "utf8");
      const edit = recordEdit({
        absPath: filePath,
        root,
        before: cp.before,
        after,
        created: cp.created || !!result.created,
      });
      pushPendingEdits(opts?.chat);
      return {
        ok: true,
        path: result.path || filePath,
        os: meta.os,
        bytes: result.bytes,
        edit_id: edit.id,
        reviewable: true,
      };
    }
    if (tool === "local_run") {
      const command = String(args.command || "").trim();
      if (!command) return { ok: false, error: "empty command", os: meta.os };
      const timeout = Math.min(Number(args.timeout_sec || 60), 180) * 1000;
      const out = await runShellCommand(command, {
        cwd: root,
        timeoutMs: timeout,
        shellPref: shellPref(),
      });
      return {
        ok: !out.exit_hint || out.exit_hint === "0",
        command,
        cwd: root,
        os: meta.os,
        shell: out.shell,
        shell_kind: out.kind,
        stdout: String(out.stdout).slice(-12000),
        stderr: String(out.stderr).slice(-4000),
        exit: out.exit_hint || "0",
      };
    }
    return { ok: false, error: `unknown tool ${tool}`, os: meta.os };
  } catch (err: any) {
    return { ok: false, error: String(err?.message || err), os: meta.os };
  }
}
