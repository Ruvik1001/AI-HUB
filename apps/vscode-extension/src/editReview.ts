import * as fs from "fs";
import * as path from "path";
import { applyStagingFile, discardStagingFile, toStagingPath } from "./worktree";

export type DiffHunk = {
  index: number;
  oldStart: number;
  newStart: number;
  oldLines: string[];
  newLines: string[];
};

export type PendingEdit = {
  id: string;
  path: string; // absolute
  relPath: string;
  before: string | null; // null = created
  after: string;
  created: boolean;
  turnId: string;
  createdAt: number;
  hunks: DiffHunk[];
  unifiedDiff: string;
};

const TTL_MS = 60 * 60 * 1000;
const _edits = new Map<string, PendingEdit>();

function purge() {
  const now = Date.now();
  for (const [k, e] of _edits) {
    if (now - e.createdAt > TTL_MS) _edits.delete(k);
  }
}

export function clearEdits(): void {
  _edits.clear();
}

export function listPendingEdits(): PendingEdit[] {
  purge();
  return [..._edits.values()].sort((a, b) => a.createdAt - b.createdAt);
}

export function getEdit(id: string): PendingEdit | undefined {
  purge();
  return _edits.get(id);
}

/** Build line hunks via simple LCS-free contiguous scan. */
export function computeHunks(before: string, after: string): DiffHunk[] {
  const a = before.split(/\r?\n/);
  const b = after.split(/\r?\n/);
  const hunks: DiffHunk[] = [];
  let i = 0;
  let j = 0;
  while (i < a.length || j < b.length) {
    if (i < a.length && j < b.length && a[i] === b[j]) {
      i++;
      j++;
      continue;
    }
    const oldStart = i;
    const newStart = j;
    // advance until we find a sync point of 2 matching lines or end
    let i2 = i;
    let j2 = j;
    let found = false;
    const limit = 400;
    for (let d = 0; d < limit && !found; d++) {
      for (let di = 0; di <= d; di++) {
        const dj = d - di;
        const ii = i + di;
        const jj = j + dj;
        if (ii <= a.length && jj <= b.length) {
          const sync =
            (ii === a.length && jj === b.length) ||
            (ii < a.length &&
              jj < b.length &&
              a[ii] === b[jj] &&
              (ii + 1 >= a.length || jj + 1 >= b.length || a[ii + 1] === b[jj + 1]));
          if (sync) {
            i2 = ii;
            j2 = jj;
            found = true;
            break;
          }
        }
      }
    }
    if (!found) {
      i2 = a.length;
      j2 = b.length;
    }
    const oldLines = a.slice(oldStart, i2);
    const newLines = b.slice(newStart, j2);
    if (oldLines.length || newLines.length) {
      hunks.push({
        index: hunks.length,
        oldStart: oldStart + 1,
        newStart: newStart + 1,
        oldLines,
        newLines,
      });
    }
    i = i2;
    j = j2;
  }
  return hunks;
}

export function formatUnifiedDiff(relPath: string, before: string | null, after: string, hunks: DiffHunk[]): string {
  const lines = [
    `--- a/${relPath}`,
    `+++ b/${relPath}`,
  ];
  if (before == null) {
    lines.push(`@@ -0,0 +1,${after.split(/\r?\n/).length} @@`);
    for (const l of after.split(/\r?\n/)) lines.push("+" + l);
    return lines.join("\n");
  }
  for (const h of hunks) {
    lines.push(
      `@@ -${h.oldStart},${h.oldLines.length} +${h.newStart},${h.newLines.length} @@`
    );
    for (const l of h.oldLines) lines.push("-" + l);
    for (const l of h.newLines) lines.push("+" + l);
  }
  return lines.join("\n");
}

function editId(absPath: string): string {
  return Buffer.from(absPath).toString("base64url").slice(0, 24);
}

export function checkpointBeforeWrite(absPath: string, root: string): { before: string | null; created: boolean } {
  if (fs.existsSync(absPath)) {
    return { before: fs.readFileSync(absPath, "utf8"), created: false };
  }
  return { before: null, created: true };
}

export function recordEdit(opts: {
  absPath: string;
  root: string;
  before: string | null;
  after: string;
  created: boolean;
  turnId?: string;
}): PendingEdit {
  purge();
  const rel = path.relative(opts.root, opts.absPath).split(path.sep).join("/") || path.basename(opts.absPath);
  const before = opts.before ?? "";
  const hunks = opts.created
    ? [
        {
          index: 0,
          oldStart: 0,
          newStart: 1,
          oldLines: [] as string[],
          newLines: opts.after.split(/\r?\n/),
        },
      ]
    : computeHunks(before, opts.after);
  const id = editId(opts.absPath);
  const entry: PendingEdit = {
    id,
    path: opts.absPath,
    relPath: rel,
    before: opts.created ? null : before,
    after: opts.after,
    created: opts.created,
    turnId: opts.turnId || "",
    createdAt: Date.now(),
    hunks,
    unifiedDiff: formatUnifiedDiff(rel, opts.created ? null : before, opts.after, hunks),
  };
  _edits.set(id, entry);
  return entry;
}

function findWorkspaceWithStaging(absPath: string): string | null {
  let dir = path.dirname(absPath);
  for (let i = 0; i < 12; i++) {
    if (fs.existsSync(path.join(dir, ".aihub"))) return dir;
    const parent = path.dirname(dir);
    if (parent === dir) break;
    dir = parent;
  }
  return null;
}

function tryApplyStaging(absPath: string, after: string): void {
  const root = findWorkspaceWithStaging(absPath);
  if (root) {
    try {
      const { staging } = toStagingPath(root, absPath);
      if (fs.existsSync(staging)) {
        applyStagingFile(root, absPath);
        return;
      }
    } catch {
      /* fall through */
    }
  }
  fs.mkdirSync(path.dirname(absPath), { recursive: true });
  fs.writeFileSync(absPath, after, "utf8");
}

function tryDiscardStaging(absPath: string): void {
  const root = findWorkspaceWithStaging(absPath);
  if (!root) return;
  try {
    discardStagingFile(root, absPath);
  } catch {
    /* ignore */
  }
}

export function acceptEdit(id: string): boolean {
  const e = _edits.get(id);
  if (!e) return false;
  try {
    tryApplyStaging(e.path, e.after);
  } catch {
    return false;
  }
  return _edits.delete(id);
}

export function rejectEdit(id: string): { ok: boolean; error?: string } {
  const e = _edits.get(id);
  if (!e) return { ok: false, error: "edit not found" };
  try {
    tryDiscardStaging(e.path);
    // Legacy path: file was already written — restore before
    if (e.created) {
      if (fs.existsSync(e.path)) {
        // Only delete if not using staging-only (workspace may be untouched)
        const stagingMaybe = path.join(path.dirname(e.path), ".aihub");
        if (!fs.existsSync(path.join(e.path.split(path.sep)[0] || "", ".aihub"))) {
          /* keep */
        }
      }
    } else if (e.before != null && fs.existsSync(e.path)) {
      // If workspace was modified in non-staging mode, restore
      const cur = fs.readFileSync(e.path, "utf8");
      if (cur === e.after) {
        fs.mkdirSync(path.dirname(e.path), { recursive: true });
        fs.writeFileSync(e.path, e.before, "utf8");
      }
    }
    if (e.created && fs.existsSync(e.path)) {
      const cur = fs.readFileSync(e.path, "utf8");
      if (cur === e.after) fs.unlinkSync(e.path);
    }
    _edits.delete(id);
    return { ok: true };
  } catch (err: any) {
    return { ok: false, error: String(err?.message || err) };
  }
}

export function acceptAllEdits(): number {
  const ids = [..._edits.keys()];
  let n = 0;
  for (const id of ids) {
    if (acceptEdit(id)) n++;
  }
  return n;
}

export function rejectAllEdits(): { ok: boolean; rejected: number; error?: string } {
  const ids = [..._edits.keys()];
  let rejected = 0;
  for (const id of ids.reverse()) {
    const r = rejectEdit(id);
    if (!r.ok) return { ok: false, rejected, error: r.error };
    rejected++;
  }
  return { ok: true, rejected };
}

/** Reject selected hunk indices; rewrite file keeping other hunks applied. */
export function rejectHunks(id: string, hunkIndices: number[]): { ok: boolean; error?: string; edit?: PendingEdit } {
  const e = _edits.get(id);
  if (!e) return { ok: false, error: "edit not found" };
  if (e.created) {
    // rejecting any hunk of a new file = reject whole file if all hunks rejected
    const rejectSet = new Set(hunkIndices);
    if (rejectSet.has(0) || hunkIndices.length >= e.hunks.length) {
      return { ...rejectEdit(id) };
    }
  }
  const rejectSet = new Set(hunkIndices);
  const keep = e.hunks.filter((h) => !rejectSet.has(h.index));
  if (keep.length === 0) {
    return { ...rejectEdit(id), edit: undefined };
  }
  const base = e.before ?? "";
  // Re-apply kept hunks onto before
  let content = base;
  // Apply from bottom to top by oldStart to keep offsets stable
  const sorted = [...keep].sort((a, b) => b.oldStart - a.oldStart);
  const lines = content.split(/\r?\n/);
  for (const h of sorted) {
    if (e.created) continue;
    const start = Math.max(0, h.oldStart - 1);
    lines.splice(start, h.oldLines.length, ...h.newLines);
  }
  if (!e.created) {
    content = lines.join("\n");
  } else {
    // created file with partial keep — only kept new lines (rare)
    content = keep.flatMap((h) => h.newLines).join("\n");
  }
  try {
    fs.writeFileSync(e.path, content, "utf8");
  } catch (err: any) {
    return { ok: false, error: String(err?.message || err) };
  }
  const updated = recordEdit({
    absPath: e.path,
    root: path.dirname(e.path), // will fix rel via caller — use parent walk
    before: e.before,
    after: content,
    created: e.created && keep.length > 0,
    turnId: e.turnId,
  });
  // Fix: recordEdit uses root for relPath — pass workspace via re-record from extension
  return { ok: true, edit: updated };
}

export function rejectHunksInWorkspace(
  id: string,
  hunkIndices: number[],
  root: string
): { ok: boolean; error?: string; edit?: PendingEdit } {
  const e = _edits.get(id);
  if (!e) return { ok: false, error: "edit not found" };
  const rejectSet = new Set(hunkIndices);
  const keep = e.hunks.filter((h) => !rejectSet.has(h.index));
  if (keep.length === 0) {
    return rejectEdit(id);
  }
  let content: string;
  if (e.created) {
    content = keep.flatMap((h) => h.newLines).join("\n");
  } else {
    const lines = (e.before ?? "").split(/\r?\n/);
    const sorted = [...keep].sort((a, b) => b.oldStart - a.oldStart);
    for (const h of sorted) {
      const start = Math.max(0, h.oldStart - 1);
      lines.splice(start, h.oldLines.length, ...h.newLines);
    }
    content = lines.join("\n");
  }
  try {
    fs.writeFileSync(e.path, content, "utf8");
  } catch (err: any) {
    return { ok: false, error: String(err?.message || err) };
  }
  const edit = recordEdit({
    absPath: e.path,
    root,
    before: e.before,
    after: content,
    created: false,
    turnId: e.turnId,
  });
  return { ok: true, edit };
}

export function publicEdit(e: PendingEdit): Record<string, unknown> {
  return {
    id: e.id,
    path: e.relPath,
    created: e.created,
    hunks: e.hunks.map((h) => ({
      index: h.index,
      oldStart: h.oldStart,
      newStart: h.newStart,
      oldCount: h.oldLines.length,
      newCount: h.newLines.length,
      preview: [
        ...h.oldLines.slice(0, 3).map((l) => "-" + l),
        ...h.newLines.slice(0, 3).map((l) => "+" + l),
      ].join("\n"),
    })),
    diff: e.unifiedDiff.slice(0, 12000),
  };
}
