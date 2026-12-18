/**
 * Typed local operation catalog — argv only, no shell string interpolation.
 * Free-form shell is a separate capability (terminal_interactive) with mandatory approval.
 */

export type Capability =
  | "read_files"
  | "search"
  | "git_read"
  | "git_write"
  | "test_execution"
  | "build"
  | "package_install"
  | "terminal_interactive"
  | "network_access";

export type OpRisk = "low" | "medium" | "high";

export type OpDef = {
  id: string;
  capability: Capability;
  risk: OpRisk;
  /** Requires explicit user modal confirmation (never silent from model tool call). */
  requiresApproval: boolean;
  description: string;
  /** Build argv from typed args; throws if invalid. */
  buildArgv: (args: Record<string, unknown>) => { file: string; argv: string[]; cwdRel?: string };
};

function str(v: unknown, name: string): string {
  const s = String(v ?? "").trim();
  if (!s) throw new Error(`missing ${name}`);
  return s;
}

function optStr(v: unknown): string | undefined {
  const s = String(v ?? "").trim();
  return s || undefined;
}

/** Reject shell metacharacters / injection in path-like args. */
export function assertSafeArgToken(token: string, label = "arg"): void {
  if (!token) throw new Error(`empty ${label}`);
  if (/[\0\r\n]/.test(token)) throw new Error(`${label} contains control chars`);
  if (/[|&;`$<>]/.test(token)) throw new Error(`${label} contains shell metacharacters`);
}

function gitFile(): string {
  return process.platform === "win32" ? "git.exe" : "git";
}

function pythonFile(): string {
  return process.platform === "win32" ? "python.exe" : "python";
}

function npmFile(): string {
  return process.platform === "win32" ? "npm.cmd" : "npm";
}

function uvFile(): string {
  return process.platform === "win32" ? "uv.exe" : "uv";
}

const OPS: OpDef[] = [
  {
    id: "git.status",
    capability: "git_read",
    risk: "low",
    requiresApproval: false,
    description: "git status --porcelain=v1",
    buildArgv: () => ({ file: gitFile(), argv: ["status", "--porcelain=v1", "-b"] }),
  },
  {
    id: "git.diff",
    capability: "git_read",
    risk: "low",
    requiresApproval: false,
    description: "git diff (optional path)",
    buildArgv: (a) => {
      const p = optStr(a.path);
      if (p) assertSafeArgToken(p, "path");
      return { file: gitFile(), argv: p ? ["diff", "--", p] : ["diff"] };
    },
  },
  {
    id: "git.log",
    capability: "git_read",
    risk: "low",
    requiresApproval: false,
    description: "git log -n N --oneline",
    buildArgv: (a) => {
      const n = Math.min(Math.max(Number(a.n || 10), 1), 50);
      return { file: gitFile(), argv: ["log", `-n${n}`, "--oneline", "--no-decorate"] };
    },
  },
  {
    id: "git.add",
    capability: "git_write",
    risk: "high",
    requiresApproval: true,
    description: "git add -- path",
    buildArgv: (a) => {
      const p = str(a.path, "path");
      assertSafeArgToken(p, "path");
      return { file: gitFile(), argv: ["add", "--", p] };
    },
  },
  {
    id: "git.commit",
    capability: "git_write",
    risk: "high",
    requiresApproval: true,
    description: "git commit -m message",
    buildArgv: (a) => {
      const msg = str(a.message, "message");
      if (/[\0\r\n]/.test(msg)) throw new Error("message contains control chars");
      return { file: gitFile(), argv: ["commit", "-m", msg] };
    },
  },
  {
    id: "test.pytest",
    capability: "test_execution",
    risk: "medium",
    requiresApproval: false,
    description: "python -m pytest (scoped args)",
    buildArgv: (a) => {
      const target = optStr(a.target) || ".";
      assertSafeArgToken(target, "target");
      const extra: string[] = [];
      if (a.q) extra.push("-q");
      const k = optStr(a.k);
      if (k) {
        assertSafeArgToken(k, "k");
        extra.push("-k", k);
      }
      return { file: pythonFile(), argv: ["-m", "pytest", target, ...extra] };
    },
  },
  {
    id: "test.npm",
    capability: "test_execution",
    risk: "medium",
    requiresApproval: false,
    description: "npm test -- (no extra script injection)",
    buildArgv: () => ({ file: npmFile(), argv: ["test", "--"] }),
  },
  {
    id: "build.npm",
    capability: "build",
    risk: "medium",
    requiresApproval: false,
    description: "npm run <script> from allowlist",
    buildArgv: (a) => {
      const script = str(a.script, "script");
      const allow = new Set(["build", "lint", "typecheck", "compile", "test"]);
      if (!allow.has(script)) throw new Error(`npm script ${script} not in allowlist`);
      return { file: npmFile(), argv: ["run", script] };
    },
  },
  {
    id: "pkg.uv_sync",
    capability: "package_install",
    risk: "high",
    requiresApproval: true,
    description: "uv sync (no network unless capability granted)",
    buildArgv: () => ({ file: uvFile(), argv: ["sync"] }),
  },
  {
    id: "pkg.npm_ci",
    capability: "package_install",
    risk: "high",
    requiresApproval: true,
    description: "npm ci",
    buildArgv: () => ({ file: npmFile(), argv: ["ci"] }),
  },
];

const BY_ID = new Map(OPS.map((o) => [o.id, o]));

export function listOps(): OpDef[] {
  return [...OPS];
}

export function getOp(id: string): OpDef | undefined {
  return BY_ID.get(String(id || "").trim());
}

export function catalogPublic(): Array<{
  id: string;
  capability: Capability;
  risk: OpRisk;
  requiresApproval: boolean;
  description: string;
}> {
  return OPS.map(({ id, capability, risk, requiresApproval, description }) => ({
    id,
    capability,
    risk,
    requiresApproval,
    description,
  }));
}

/** Production profile: free-form shell strings are never an automatic path. */
export function freeformShellAllowed(cfg: {
  allowTrustedShell?: boolean;
  executionProfile?: string;
}): boolean {
  const profile = (cfg.executionProfile || "production").toLowerCase();
  if (profile === "production" || profile === "prod") {
    return false;
  }
  return !!cfg.allowTrustedShell;
}
