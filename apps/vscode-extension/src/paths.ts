import * as fs from "fs";
import * as path from "path";
import * as os from "os";

const DENY_SUBSTR = [".env", ".pem", "secrets", "id_rsa", "credentials", ".git/config"];

/** Case-fold paths on Windows; keep POSIX as-is. */
export function normKey(p: string): string {
  const n = path.normalize(p);
  return process.platform === "win32" ? n.toLowerCase() : n;
}

export function isUncPath(p: string): boolean {
  // \\server\share or //server/share or \\?\UNC\...
  return /^(\\\\|\/\/)/.test(p) || /^\\\\\?\\unc\\/i.test(p);
}

export function hasDriveTrick(p: string, root: string): boolean {
  if (process.platform !== "win32") return false;
  const abs = path.resolve(p);
  const rootDrive = path.parse(path.resolve(root)).root.toLowerCase();
  const candDrive = path.parse(abs).root.toLowerCase();
  return !!rootDrive && !!candDrive && rootDrive !== candDrive;
}

export function isInsideRoot(candidate: string, root: string): boolean {
  if (isUncPath(candidate) || isUncPath(root)) return false;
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

/**
 * Resolve a user/model path strictly inside workspace root.
 * Blocks: traversal, symlink escape, UNC, cross-drive, null bytes, sensitive names.
 */
export function resolveInWorkspace(p: string, workspaceRoot: string): string {
  if (!p || /[\0]/.test(p)) {
    throw new Error("Invalid path");
  }
  if (isUncPath(p)) {
    throw new Error("UNC paths are not allowed");
  }
  // Windows extended-length / device paths
  if (/^\\\\\?\\/i.test(p) || /^\/\//.test(p)) {
    throw new Error("Extended/device paths are not allowed");
  }

  const rootReal = realOrResolve(workspaceRoot);
  if (isUncPath(rootReal)) {
    throw new Error("Workspace root cannot be UNC");
  }

  const abs = path.isAbsolute(p) ? p : path.join(rootReal, p);
  if (hasDriveTrick(abs, rootReal)) {
    throw new Error(`Path outside workspace drive: ${p}`);
  }

  const resolved = path.resolve(abs);
  // Prefer realpath so symlinks cannot escape the workspace.
  let finalPath = resolved;
  try {
    if (fs.existsSync(resolved)) {
      finalPath = fs.realpathSync.native(resolved);
    } else {
      // Resolve parent realpath + basename (blocks symlink parent escape)
      const parent = path.dirname(resolved);
      if (fs.existsSync(parent)) {
        finalPath = path.join(fs.realpathSync.native(parent), path.basename(resolved));
      }
    }
  } catch {
    finalPath = resolved;
  }

  if (!isInsideRoot(finalPath, rootReal) && !isInsideRoot(resolved, rootReal)) {
    throw new Error(`Path outside workspace: ${p}`);
  }
  // If resolved is inside but realpath escaped — deny
  if (!isInsideRoot(finalPath, rootReal)) {
    throw new Error(`Symlink escape blocked: ${p}`);
  }

  const check = normKey(finalPath);
  if (DENY_SUBSTR.some((d) => check.includes(d.toLowerCase()))) {
    throw new Error(`Blocked sensitive path: ${p}`);
  }
  // Malicious filenames
  const base = path.basename(finalPath);
  if (base === "." || base === ".." || /[\x00-\x1f]/.test(base)) {
    throw new Error(`Blocked malicious filename: ${base}`);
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
