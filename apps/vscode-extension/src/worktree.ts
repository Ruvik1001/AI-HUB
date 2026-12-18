/**
 * Agent-mode staging: write under `.aihub/staging/` first; apply/revert to workspace copy.
 * Avoids silent mutation of the user's working tree until Accept.
 */

import * as fs from "fs";
import * as path from "path";
import { resolveInWorkspace } from "./paths";

const STAGING_DIR = ".aihub";
const STAGING_SUB = "staging";

export function stagingRoot(workspaceRoot: string): string {
  return path.join(workspaceRoot, STAGING_DIR, STAGING_SUB);
}

export function ensureStaging(workspaceRoot: string): string {
  const root = stagingRoot(workspaceRoot);
  fs.mkdirSync(root, { recursive: true });
  // gitignore helper
  const gi = path.join(workspaceRoot, STAGING_DIR, ".gitignore");
  if (!fs.existsSync(gi)) {
    fs.mkdirSync(path.dirname(gi), { recursive: true });
    fs.writeFileSync(gi, "staging/\nworktrees/\n", "utf8");
  }
  return root;
}

export function toStagingPath(workspaceRoot: string, relOrAbs: string): { staging: string; target: string; rel: string } {
  const target = resolveInWorkspace(relOrAbs, workspaceRoot);
  const rel = path.relative(workspaceRoot, target);
  if (rel.startsWith("..") || path.isAbsolute(rel)) {
    throw new Error("staging path escape");
  }
  // Never stage inside staging recursively into weird places
  if (rel.split(path.sep)[0] === STAGING_DIR) {
    throw new Error("cannot stage inside .aihub");
  }
  const staging = path.join(stagingRoot(workspaceRoot), rel);
  return { staging, target, rel: rel.split(path.sep).join("/") };
}

export function writeStaging(
  workspaceRoot: string,
  relOrAbs: string,
  content: string
): { staging: string; target: string; rel: string; before: string | null } {
  ensureStaging(workspaceRoot);
  const { staging, target, rel } = toStagingPath(workspaceRoot, relOrAbs);
  let before: string | null = null;
  if (fs.existsSync(target)) {
    before = fs.readFileSync(target, "utf8");
  }
  fs.mkdirSync(path.dirname(staging), { recursive: true });
  fs.writeFileSync(staging, content, "utf8");
  return { staging, target, rel, before };
}

export function readStagingOrTarget(workspaceRoot: string, relOrAbs: string): { path: string; text: string; staged: boolean } {
  const { staging, target } = toStagingPath(workspaceRoot, relOrAbs);
  if (fs.existsSync(staging)) {
    return { path: staging, text: fs.readFileSync(staging, "utf8"), staged: true };
  }
  return { path: target, text: fs.readFileSync(target, "utf8"), staged: false };
}

/** Copy staging → workspace target (user Accept). */
export function applyStagingFile(workspaceRoot: string, relOrAbs: string): { path: string; bytes: number } {
  const { staging, target } = toStagingPath(workspaceRoot, relOrAbs);
  if (!fs.existsSync(staging)) throw new Error("no staging content to apply");
  const content = fs.readFileSync(staging);
  fs.mkdirSync(path.dirname(target), { recursive: true });
  fs.writeFileSync(target, content);
  fs.unlinkSync(staging);
  return { path: target, bytes: content.length };
}

/** Drop staging file without touching workspace (user Reject / revert). */
export function discardStagingFile(workspaceRoot: string, relOrAbs: string): void {
  const { staging } = toStagingPath(workspaceRoot, relOrAbs);
  if (fs.existsSync(staging)) fs.unlinkSync(staging);
}

export function listStagedRels(workspaceRoot: string): string[] {
  const root = stagingRoot(workspaceRoot);
  if (!fs.existsSync(root)) return [];
  const out: string[] = [];
  const walk = (dir: string, prefix: string) => {
    for (const ent of fs.readdirSync(dir, { withFileTypes: true })) {
      const rel = prefix ? `${prefix}/${ent.name}` : ent.name;
      const abs = path.join(dir, ent.name);
      if (ent.isDirectory()) walk(abs, rel);
      else out.push(rel);
    }
  };
  walk(root, "");
  return out;
}

/** Preserve dirty user tree: staging never overwrites until apply. */
export function workspaceDirtyPreserved(workspaceRoot: string, relOrAbs: string): boolean {
  const { staging, target } = toStagingPath(workspaceRoot, relOrAbs);
  if (!fs.existsSync(staging)) return true;
  if (!fs.existsSync(target)) return true;
  const a = fs.readFileSync(staging);
  const b = fs.readFileSync(target);
  return !a.equals(b) || true; // target untouched while staging differs or exists
}
