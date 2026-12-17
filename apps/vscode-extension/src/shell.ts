import * as fs from "fs";
import * as os from "os";
import * as path from "path";
import { execFile, exec } from "child_process";
import { promisify } from "util";

const execAsync = promisify(exec);
const execFileAsync = promisify(execFile);

export type ShellPref = "auto" | "powershell" | "cmd" | "bash" | "sh";

const RUN_DENY: RegExp[] = [
  /\brm\s+(-[a-zA-Z]*f[a-zA-Z]*\s+)?\/(\s|$)/,
  /\bmkfs(\.|$)/i,
  /:\(\)\s*\{\s*:\s*\|\s*:\s*&\s*\}\s*;/,
  /\bformat\s+[a-z]:/i,
  /\b(Remove-Item|del)\s+.*[A-Za-z]:\\\s*$/i,
  /\bdd\s+if=.*\s+of=\/dev\//i,
];

export function assertSafeCommand(command: string): void {
  const c = command.trim();
  if (!c) throw new Error("empty command");
  for (const re of RUN_DENY) {
    if (re.test(c)) throw new Error(`Blocked dangerous command pattern`);
  }
}

function whichExists(bin: string): boolean {
  if (process.platform === "win32") {
    return false; // resolved via PATH by the shell itself
  }
  return fs.existsSync(bin);
}

/** Resolve interactive shell binary for this OS. */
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
  // auto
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
  };
}

function platOs(): "windows" | "linux" | "macos" | "other" {
  if (process.platform === "win32") return "windows";
  if (process.platform === "linux") return "linux";
  if (process.platform === "darwin") return "macos";
  return "other";
}

export async function runShellCommand(
  command: string,
  opts: { cwd: string; timeoutMs: number; shellPref: ShellPref }
): Promise<{ stdout: string; stderr: string; shell: string; kind: string; exit_hint?: string }> {
  assertSafeCommand(command);
  const { shell, kind } = resolveShell(opts.shellPref);
  const common = {
    cwd: opts.cwd || undefined,
    timeout: opts.timeoutMs,
    maxBuffer: 2_000_000,
    windowsHide: true,
    env: { ...process.env },
  };

  try {
    if (kind === "powershell") {
      const { stdout, stderr } = await execFileAsync(
        shell,
        ["-NoProfile", "-NonInteractive", "-Command", command],
        common
      );
      return { stdout: String(stdout), stderr: String(stderr), shell, kind };
    }
    if (kind === "cmd") {
      const { stdout, stderr } = await execFileAsync(shell, ["/d", "/s", "/c", command], common);
      return { stdout: String(stdout), stderr: String(stderr), shell, kind };
    }
    // bash: login+command for Ubuntu PATH; plain sh: -c only
    const shArgs = kind === "bash" ? ["-lc", command] : ["-c", command];
    const { stdout, stderr } = await execFileAsync(shell, shArgs, common);
    return { stdout: String(stdout), stderr: String(stderr), shell, kind };
  } catch (err: any) {
    // execFile throws on non-zero exit; still return captured streams when present
    if (err?.stdout !== undefined || err?.stderr !== undefined) {
      return {
        stdout: String(err.stdout || ""),
        stderr: String(err.stderr || err.message || ""),
        shell,
        kind,
        exit_hint: String(err.code ?? err.status ?? "error"),
      };
    }
    // Last resort: platform default shell via exec
    const { stdout, stderr } = await execAsync(command, { ...common, shell });
    return { stdout: String(stdout), stderr: String(stderr), shell, kind };
  }
}
