/**
 * Shell helpers — display metadata only.
 * Execution goes through opsCatalog + execTyped (argv). Free-form shell is
 * terminal_interactive with mandatory approval and is disabled in production profile.
 */

import * as fs from "fs";
import * as os from "os";
import * as path from "path";

export type ShellPref = "auto" | "powershell" | "cmd" | "bash" | "sh";

function whichExists(bin: string): boolean {
  if (process.platform === "win32") {
    return false;
  }
  return fs.existsSync(bin);
}

/** Resolve interactive shell binary for this OS (metadata / trusted opt-in only). */
export function resolveShell(pref: ShellPref = "auto"): { shell: string; kind: string } {
  const plat = process.platform;
  if (pref === "powershell") {
    if (plat === "win32") return { shell: "powershell.exe", kind: "powershell" };
    return { shell: whichExists("/usr/bin/pwsh") ? "/usr/bin/pwsh" : "pwsh", kind: "powershell" };
  }
  if (pref === "cmd") {
    if (plat === "win32") return { shell: process.env.ComSpec || "cmd.exe", kind: "cmd" };
    return { shell: "/bin/sh", kind: "sh" };
  }
  if (pref === "bash") {
    if (plat === "win32") return { shell: "bash.exe", kind: "bash" };
    if (whichExists("/bin/bash")) return { shell: "/bin/bash", kind: "bash" };
    return { shell: "/bin/sh", kind: "sh" };
  }
  if (pref === "sh") {
    return { shell: plat === "win32" ? "bash.exe" : "/bin/sh", kind: "sh" };
  }
  if (plat === "win32") {
    return { shell: "powershell.exe", kind: "powershell" };
  }
  if (whichExists("/bin/bash")) return { shell: "/bin/bash", kind: "bash" };
  return { shell: "/bin/sh", kind: "sh" };
}

export function deviceMeta(workspaceRoot: string | undefined, shellPref: ShellPref, extensionVersion: string) {
  const { shell, kind } = resolveShell(shellPref);
  return {
    os: platOs(),
    platform: process.platform,
    arch: process.arch,
    release: os.release(),
    shell,
    shell_kind: kind,
    hostname: os.hostname(),
    home: os.homedir(),
    workspace: workspaceRoot || null,
    path_sep: path.sep,
    extension: extensionVersion,
    exec_model: "typed_ops",
    freeform_shell: false,
  };
}

function platOs(): "windows" | "linux" | "macos" | "other" {
  if (process.platform === "win32") return "windows";
  if (process.platform === "linux") return "linux";
  if (process.platform === "darwin") return "macos";
  return "other";
}

/** @deprecated Use typed ops via runTypedOp — regex deny-lists are not a security boundary. */
export function assertSafeCommand(_command: string): void {
  throw new Error(
    "Free-form local_run command strings are disabled. Use local_exec with a typed op " +
      "(git.status, test.pytest, …) or enable trusted interactive terminal with approval."
  );
}
