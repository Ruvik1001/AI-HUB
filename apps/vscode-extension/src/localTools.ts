import * as fs from "fs";
import * as path from "path";
import * as vscode from "vscode";
import { confirmInteractiveTerminal, confirmLocalOperation } from "./approvals";
import { localApplyPatch } from "./applyPatch";
import {
  checkpointBeforeWrite,
  listPendingEdits,
  publicEdit,
  recordEdit,
} from "./editReview";
import { runArgv } from "./execTyped";
import { localGlob, localGrep, localTree } from "./localSearch";
import { catalogPublic, freeformShellAllowed, getOp } from "./opsCatalog";
import { resolveInWorkspace } from "./paths";
import { deviceMeta, resolveShell, type ShellPref } from "./shell";
import { extensionVersion } from "./version";
import {
  discardStagingFile,
  listStagedRels,
  writeStaging,
  applyStagingFile,
} from "./worktree";

export type ChatPoster = { post: (payload: Record<string, unknown>) => void };

function workspaceRoot(): string | undefined {
  return vscode.workspace.workspaceFolders?.[0]?.uri.fsPath;
}

function shellPref(): ShellPref {
  return (
    (vscode.workspace.getConfiguration("aihub").get<string>("shell") as ShellPref) || "auto"
  );
}

function sessionMode(): string {
  return vscode.workspace.getConfiguration("aihub").get<string>("sessionMode") || "ask";
}

function executionProfile(): string {
  return (
    vscode.workspace.getConfiguration("aihub").get<string>("executionProfile") || "production"
  );
}

function allowTrustedShell(): boolean {
  return !!vscode.workspace.getConfiguration("aihub").get<boolean>("allowTrustedShell");
}

function useStagingWrites(): boolean {
  const mode = sessionMode().toLowerCase();
  return mode === "agent" || mode === "debug" || mode === "multitask";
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

async function runTypedOp(
  opId: string,
  args: Record<string, unknown>,
  meta: ReturnType<typeof currentDeviceMeta>
): Promise<Record<string, unknown>> {
  const root = workspaceRoot();
  if (!root) return { ok: false, error: "No workspace folder", os: meta.os };
  const op = getOp(opId);
  if (!op) {
    return {
      ok: false,
      error: `unknown_op:${opId}`,
      hint: "Use local_exec with a catalog op id",
      catalog: catalogPublic().map((c) => c.id),
      os: meta.os,
    };
  }
  let built;
  try {
    built = op.buildArgv(args);
  } catch (err: any) {
    return { ok: false, error: String(err?.message || err), op: opId, os: meta.os };
  }

  if (op.requiresApproval) {
    const allowed = await confirmLocalOperation({
      title: `Allow ${op.id}?`,
      detail: op.description,
      operation: `${built.file} ${built.argv.join(" ")}`.slice(0, 800),
      scope: root,
      risk: op.risk === "low" ? "medium" : op.risk,
    });
    if (!allowed) {
      return {
        ok: false,
        error: "user_denied",
        op: opId,
        capability: op.capability,
        os: meta.os,
      };
    }
  }

  const timeout = Math.min(Number(args.timeout_sec || 60), 180) * 1000;
  chatProgress(op.id, built.file, built.argv);
  const result = await runArgv(built.file, built.argv, { cwd: root, timeoutMs: timeout });
  return {
    ok: result.ok,
    op: opId,
    capability: op.capability,
    risk: op.risk,
    argv: result.argv,
    cwd: root,
    os: meta.os,
    stdout: result.stdout.slice(-12000),
    stderr: result.stderr.slice(-4000),
    exit_code: result.exit_code,
    truncated: result.truncated,
    timed_out: result.timed_out,
    cancelled: result.cancelled,
    duration_ms: result.duration_ms,
  };
}

function chatProgress(op: string, file: string, argv: string[]) {
  // Progress is surfaced via bridge tool events; keep a status-bar hint.
  void vscode.window.setStatusBarMessage(
    `AI Hub: ${op} (${file} ${argv.slice(0, 3).join(" ")}…)`,
    5000
  );
}

async function runTrustedInteractiveShell(
  command: string,
  meta: ReturnType<typeof currentDeviceMeta>
): Promise<Record<string, unknown>> {
  const root = workspaceRoot();
  if (!root) return { ok: false, error: "No workspace folder", os: meta.os };

  if (
    !freeformShellAllowed({
      allowTrustedShell: allowTrustedShell(),
      executionProfile: executionProfile(),
    })
  ) {
    return {
      ok: false,
      error: "freeform_shell_disabled",
      message:
        "Production profile has no arbitrary host shell. Use local_exec typed ops, or set aihub.executionProfile=dev and aihub.allowTrustedShell=true with interactive approval.",
      catalog: catalogPublic().map((c) => c.id),
      os: meta.os,
    };
  }

  const approved = await confirmInteractiveTerminal(command, root);
  if (!approved) {
    return { ok: false, error: "user_denied", capability: "terminal_interactive", os: meta.os };
  }

  const { shell, kind } = resolveShell(shellPref());
  const timeout = Math.min(180, 120) * 1000;
  let file = shell;
  let argv: string[];
  if (kind === "powershell") {
    argv = ["-NoProfile", "-NonInteractive", "-Command", command];
  } else if (kind === "cmd") {
    argv = ["/d", "/s", "/c", command];
  } else if (kind === "bash") {
    argv = ["-lc", command];
  } else {
    argv = ["-c", command];
  }

  const result = await runArgv(file, argv, { cwd: root, timeoutMs: timeout });
  return {
    ok: result.ok,
    capability: "terminal_interactive",
    approved: true,
    command,
    shell,
    shell_kind: kind,
    cwd: root,
    os: meta.os,
    stdout: result.stdout.slice(-12000),
    stderr: result.stderr.slice(-4000),
    exit_code: result.exit_code,
    truncated: result.truncated,
    timed_out: result.timed_out,
  };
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
        capability: "read_files",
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
        capability: "read_files",
        text: text.slice(0, maxChars) + (text.length > maxChars ? "…[truncated]" : ""),
        chars: text.length,
      };
    }
    if (tool === "local_grep") return { ...localGrep(root, args), os: meta.os, capability: "search" };
    if (tool === "local_glob") return { ...localGlob(root, args), os: meta.os, capability: "search" };
    if (tool === "local_tree") return { ...localTree(root, args), os: meta.os, capability: "search" };

    if (tool === "local_write") {
      const content = String(args.content ?? "");
      if (useStagingWrites() && root) {
        const staged = writeStaging(root, String(args.path || ""), content);
        const edit = recordEdit({
          absPath: staged.target,
          root,
          before: staged.before,
          after: content,
          created: staged.before == null,
        });
        pushPendingEdits(opts?.chat);
        return {
          ok: true,
          path: staged.target,
          staging_path: staged.staging,
          staged: true,
          rel: staged.rel,
          os: meta.os,
          bytes: Buffer.byteLength(content, "utf8"),
          edit_id: edit.id,
          reviewable: true,
          message: "Written to .aihub/staging — Accept to apply to workspace",
        };
      }
      const filePath = resolveSafe(String(args.path || ""));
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
      if (useStagingWrites() && root) {
        const filePath = resolveSafe(String(args.path || ""));
        const before = fs.existsSync(filePath) ? fs.readFileSync(filePath, "utf8") : "";
        const oldS = String(args.old_string || "");
        const newS = String(args.new_string ?? "");
        if (!oldS) {
          return {
            ok: false,
            error: "agent mode staging requires old_string/new_string (unified patch apply after Accept)",
            os: meta.os,
          };
        }
        if (!before.includes(oldS)) return { ok: false, error: "old_string not found", os: meta.os };
        const after = args.replace_all ? before.split(oldS).join(newS) : before.replace(oldS, newS);
        const staged = writeStaging(root, String(args.path || ""), after);
        const edit = recordEdit({
          absPath: staged.target,
          root,
          before: before || null,
          after,
          created: !before,
        });
        pushPendingEdits(opts?.chat);
        return {
          ok: true,
          path: staged.target,
          staging_path: staged.staging,
          staged: true,
          os: meta.os,
          edit_id: edit.id,
          reviewable: true,
          message: "Patched in .aihub/staging — Accept to apply",
        };
      }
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

    if (tool === "local_exec") {
      const opId = String(args.op || args.operation || "").trim();
      return runTypedOp(opId, args, meta);
    }

    if (tool === "local_ops_catalog") {
      return { ok: true, ops: catalogPublic(), os: meta.os, exec_model: "typed_ops" };
    }

    if (tool === "local_staging_apply") {
      if (!root) return { ok: false, error: "No workspace folder" };
      const rel = String(args.path || "");
      const out = applyStagingFile(root, rel);
      return { ok: true, ...out, os: meta.os };
    }

    if (tool === "local_staging_discard") {
      if (!root) return { ok: false, error: "No workspace folder" };
      discardStagingFile(root, String(args.path || ""));
      return { ok: true, discarded: true, os: meta.os };
    }

    if (tool === "local_staging_list") {
      if (!root) return { ok: false, error: "No workspace folder" };
      return { ok: true, staged: listStagedRels(root), os: meta.os };
    }

    if (tool === "local_run") {
      // Legacy free-form command — production deny; optional trusted interactive path.
      const command = String(args.command || "").trim();
      const opId = String(args.op || args.operation || "").trim();
      if (opId) return runTypedOp(opId, args, meta);
      if (!command) {
        return {
          ok: false,
          error: "empty command — prefer local_exec { op }",
          catalog: catalogPublic().map((c) => c.id),
          os: meta.os,
        };
      }
      return runTrustedInteractiveShell(command, meta);
    }

    return { ok: false, error: `unknown tool ${tool}`, os: meta.os };
  } catch (err: any) {
    return { ok: false, error: String(err?.message || err), os: meta.os };
  }
}
