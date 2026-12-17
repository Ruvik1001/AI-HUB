import * as fs from "fs";
import * as path from "path";
import { spawnSync } from "child_process";
import { isInsideRoot, resolveInWorkspace } from "./paths";

const IGNORE_DIRS = new Set([
  "node_modules",
  ".git",
  "dist",
  "out",
  "build",
  ".venv",
  "venv",
  "__pycache__",
  ".next",
  "coverage",
  ".turbo",
  ".cache",
]);

function shouldSkipDir(name: string): boolean {
  return IGNORE_DIRS.has(name) || name.startsWith(".");
}

function relPath(abs: string, root: string): string {
  const r = path.relative(root, abs);
  return r.split(path.sep).join("/");
}

function walkFiles(
  dir: string,
  root: string,
  out: string[],
  opts: { maxFiles: number; globHint?: RegExp }
): void {
  if (out.length >= opts.maxFiles) return;
  let entries: fs.Dirent[];
  try {
    entries = fs.readdirSync(dir, { withFileTypes: true });
  } catch {
    return;
  }
  for (const e of entries) {
    if (out.length >= opts.maxFiles) return;
    const full = path.join(dir, e.name);
    if (e.isDirectory()) {
      if (shouldSkipDir(e.name)) continue;
      walkFiles(full, root, out, opts);
      continue;
    }
    if (!e.isFile()) continue;
    const rel = relPath(full, root);
    if (opts.globHint && !opts.globHint.test(rel) && !opts.globHint.test(e.name)) continue;
    out.push(full);
  }
}

/** Convert simple glob (** / *.ts) to RegExp. */
export function globToRegExp(glob: string): RegExp {
  let g = glob.trim() || "**/*";
  g = g.replace(/\\/g, "/");
  let re = "";
  for (let i = 0; i < g.length; i++) {
    const c = g[i];
    if (c === "*" && g[i + 1] === "*") {
      re += ".*";
      i++;
      if (g[i + 1] === "/") i++;
      continue;
    }
    if (c === "*") {
      re += "[^/]*";
      continue;
    }
    if (c === "?") {
      re += "[^/]";
      continue;
    }
    if ("+.^$()[]{}|".includes(c)) {
      re += "\\" + c;
      continue;
    }
    re += c;
  }
  return new RegExp("^" + re + "$", "i");
}

function tryRg(
  root: string,
  pattern: string,
  opts: { searchPath: string; globFilter: string | undefined; maxHits: number }
): { ok: true; hits: Array<{ path: string; line: number; text: string }> } | { ok: false } {
  const { searchPath, globFilter, maxHits } = opts;
  const args = ["--json", "-n", "--max-count", String(maxHits), "--heading", "-S"];
  if (globFilter) {
    args.push("--glob", globFilter);
  }
  args.push("--", pattern, searchPath);
  try {
    const r = spawnSync("rg", args, {
      cwd: root,
      encoding: "utf8",
      timeout: 15000,
      maxBuffer: 4 * 1024 * 1024,
      windowsHide: true,
    });
    if (r.error || (r.status !== 0 && r.status !== 1)) {
      return { ok: false };
    }
    const hits: Array<{ path: string; line: number; text: string }> = [];
    for (const line of String(r.stdout || "").split("\n")) {
      if (!line.trim()) continue;
      try {
        const obj = JSON.parse(line);
        if (obj?.type !== "match") continue;
        const data = obj.data || {};
        const p = String(data.path?.text || "");
        const ln = Number(data.line_number || 0);
        const text = String(data.lines?.text || "").replace(/\r?\n$/, "");
        if (!p) continue;
        const abs = path.isAbsolute(p) ? p : path.join(root, p);
        hits.push({ path: relPath(abs, root), line: ln, text: text.slice(0, 240) });
        if (hits.length >= maxHits) break;
      } catch {
        /* skip */
      }
    }
    return { ok: true, hits };
  } catch {
    return { ok: false };
  }
}

function nodeGrep(
  root: string,
  pattern: string,
  opts: { searchPath: string; globFilter: string | undefined; maxHits: number }
): Array<{ path: string; line: number; text: string }> {
  const { searchPath, globFilter, maxHits } = opts;
  let re: RegExp;
  try {
    re = new RegExp(pattern, "i");
  } catch {
    re = new RegExp(pattern.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"), "i");
  }
  const globRe = globFilter ? globToRegExp(globFilter.includes("/") ? globFilter : "**/" + globFilter) : undefined;
  const files: string[] = [];
  const start = fs.existsSync(searchPath) && fs.statSync(searchPath).isDirectory() ? searchPath : root;
  if (fs.existsSync(searchPath) && fs.statSync(searchPath).isFile()) {
    files.push(searchPath);
  } else {
    walkFiles(start, root, files, { maxFiles: 4000, globHint: globRe });
  }
  const hits: Array<{ path: string; line: number; text: string }> = [];
  for (const file of files) {
    if (hits.length >= maxHits) break;
    let text: string;
    try {
      const st = fs.statSync(file);
      if (st.size > 1_500_000) continue;
      text = fs.readFileSync(file, "utf8");
    } catch {
      continue;
    }
    if (text.includes("\0")) continue;
    const lines = text.split(/\r?\n/);
    for (let i = 0; i < lines.length; i++) {
      if (hits.length >= maxHits) break;
      if (re.test(lines[i])) {
        hits.push({
          path: relPath(file, root),
          line: i + 1,
          text: lines[i].slice(0, 240),
        });
      }
    }
  }
  return hits;
}

export function localGrep(
  root: string,
  args: Record<string, unknown>
): Record<string, unknown> {
  const pattern = String(args.pattern || "").trim();
  if (!pattern) return { ok: false, error: "pattern required" };
  const maxHits = Math.min(Math.max(Number(args.max_hits || 40), 1), 120);
  const globFilter = args.glob ? String(args.glob) : undefined;
  let searchPath = root;
  if (args.path) {
    searchPath = resolveInWorkspace(String(args.path), root);
  }
  const rg = tryRg(root, pattern, { searchPath, globFilter, maxHits });
  const hits = rg.ok ? rg.hits : nodeGrep(root, pattern, { searchPath, globFilter, maxHits });
  return {
    ok: true,
    pattern,
    engine: rg.ok ? "rg" : "node",
    hits,
    count: hits.length,
    truncated: hits.length >= maxHits,
  };
}

export function localGlob(
  root: string,
  args: Record<string, unknown>
): Record<string, unknown> {
  const pattern = String(args.pattern || args.glob || "").trim();
  if (!pattern) return { ok: false, error: "pattern required" };
  const maxHits = Math.min(Math.max(Number(args.max_hits || 80), 1), 200);
  const start = args.path ? resolveInWorkspace(String(args.path), root) : root;
  const re = globToRegExp(pattern.includes("/") || pattern.startsWith("*") ? pattern : "**/" + pattern);
  const files: string[] = [];
  walkFiles(start, root, files, { maxFiles: 8000 });
  const hits: string[] = [];
  for (const f of files) {
    const rel = relPath(f, root);
    if (re.test(rel) || re.test(path.basename(f))) {
      hits.push(rel);
      if (hits.length >= maxHits) break;
    }
  }
  return { ok: true, pattern, hits, count: hits.length, truncated: hits.length >= maxHits };
}

export function localTree(
  root: string,
  args: Record<string, unknown>
): Record<string, unknown> {
  const depth = Math.min(Math.max(Number(args.depth || 2), 1), 4);
  const start = args.path ? resolveInWorkspace(String(args.path), root) : root;
  const maxEntries = Math.min(Math.max(Number(args.max_entries || 120), 20), 300);
  const lines: string[] = [];
  let count = 0;

  function walk(dir: string, prefix: string, d: number) {
    if (count >= maxEntries || d > depth) return;
    let entries: fs.Dirent[];
    try {
      entries = fs.readdirSync(dir, { withFileTypes: true });
    } catch {
      return;
    }
    entries.sort((a, b) => {
      if (a.isDirectory() !== b.isDirectory()) return a.isDirectory() ? -1 : 1;
      return a.name.localeCompare(b.name);
    });
    for (const e of entries) {
      if (count >= maxEntries) break;
      if (e.isDirectory() && shouldSkipDir(e.name)) continue;
      const mark = e.isDirectory() ? "/" : "";
      lines.push(`${prefix}${e.name}${mark}`);
      count++;
      if (e.isDirectory() && d < depth) {
        walk(path.join(dir, e.name), prefix + "  ", d + 1);
      }
    }
  }

  const label = isInsideRoot(start, root) ? relPath(start, root) || "." : ".";
  lines.push(label === "." ? "." : label + "/");
  walk(start, "", 1);
  return {
    ok: true,
    path: label,
    depth,
    tree: lines.join("\n"),
    entries: count,
    truncated: count >= maxEntries,
  };
}
