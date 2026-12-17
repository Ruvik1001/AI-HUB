import * as fs from "fs";
import * as path from "path";
import * as os from "os";

const DENY_SUBSTR = [".env", ".pem", "secrets", "id_rsa", "credentials"];

/** Case-fold paths on Windows; keep POSIX as-is. */
export function normKey(p: string): string {
  const n = path.normalize(p);
  return process.platform === "win32" ? n.toLowerCase() : n;
}

export function isInsideRoot(candidate: string, root: string): boolean {
  const c = normKey(candidate);
  const r = normKey(root);
  const sep = path.sep;
  return c === r || c.startsWith(r.endsWith(sep) ? r : r + sep);
}

export function realOrResolve(p: string): string {
  try {
    return fs.realpathSync.native(p);
  } catch {
    return path.resolve(p);
  }
}

export function resolveInWorkspace(p: string, workspaceRoot: string): string {
  const rootReal = realOrResolve(workspaceRoot);
  const abs = path.isAbsolute(p) ? p : path.join(rootReal, p);
  const resolved = path.resolve(abs);
  // Prefer realpath so Linux symlinks cannot escape the workspace.
  let finalPath = resolved;
  try {
    if (fs.existsSync(resolved)) {
      finalPath = fs.realpathSync.native(resolved);
    }
  } catch {
    finalPath = resolved;
  }
  if (!isInsideRoot(finalPath, rootReal) && !isInsideRoot(resolved, rootReal)) {
    throw new Error(`Path outside workspace: ${p}`);
  }
  const check = normKey(finalPath);
  if (DENY_SUBSTR.some((d) => check.includes(d.toLowerCase()))) {
    throw new Error(`Blocked sensitive path: ${p}`);
  }
  return finalPath;
}

export function pathLooksSensitive(filePath: string): boolean {
  const check = normKey(filePath);
  return DENY_SUBSTR.some((d) => check.includes(d.toLowerCase()));
}

export function homeDir(): string {
  return os.homedir();
}
