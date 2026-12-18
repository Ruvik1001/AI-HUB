/** Single source of truth: package.json version (device metadata + UI). */
import * as fs from "fs";
import * as path from "path";

let cached: string | undefined;

function resolvePackageRoot(extensionPath?: string): string {
  if (extensionPath) return extensionPath;
  const candidates = [path.join(__dirname, ".."), path.join(__dirname, "..", "..")];
  for (const c of candidates) {
    if (fs.existsSync(path.join(c, "package.json"))) return c;
  }
  return path.join(__dirname, "..");
}

export function extensionVersion(extensionPath?: string): string {
  if (cached && !extensionPath) return cached;
  try {
    const root = resolvePackageRoot(extensionPath);
    const pkg = JSON.parse(fs.readFileSync(path.join(root, "package.json"), "utf8"));
    const ver = String(pkg.version || "0.0.0");
    if (!extensionPath) cached = ver;
    return ver;
  } catch {
    return cached || "0.0.0";
  }
}
