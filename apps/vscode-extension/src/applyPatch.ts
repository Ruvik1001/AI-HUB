import * as fs from "fs";
import * as path from "path";
import { resolveInWorkspace } from "./paths";

/**
 * Apply a surgical edit: preferred `old_string`/`new_string` (search-replace),
 * or a unified diff / raw `patch` body.
 */
export function applyPatchToContent(
  original: string,
  args: Record<string, unknown>
): { ok: true; content: string } | { ok: false; error: string } {
  const oldStr = args.old_string != null ? String(args.old_string) : "";
  const newStr = args.new_string != null ? String(args.new_string) : null;
  if (oldStr && newStr != null) {
    const replaceAll = Boolean(args.replace_all);
    if (!original.includes(oldStr)) {
      return { ok: false, error: "old_string not found in file" };
    }
    if (!replaceAll) {
      const idx = original.indexOf(oldStr);
      const second = original.indexOf(oldStr, idx + oldStr.length);
      if (second !== -1) {
        return {
          ok: false,
          error: "old_string matches multiple times — pass replace_all=true or a more unique string",
        };
      }
      return {
        ok: true,
        content: original.slice(0, idx) + newStr + original.slice(idx + oldStr.length),
      };
    }
    return { ok: true, content: original.split(oldStr).join(newStr) };
  }

  const patch = String(args.patch || args.diff || "").trim();
  if (!patch) {
    return { ok: false, error: "provide old_string+new_string or patch" };
  }

  // Simple unified-diff apply (single file, @@ hunks)
  if (patch.includes("@@")) {
    return applyUnifiedDiff(original, patch);
  }

  // Fallback: treat patch as full new content when short marker present
  if (args.full_content != null) {
    return { ok: true, content: String(args.full_content) };
  }

  return { ok: false, error: "unrecognized patch format — use old_string/new_string" };
}

function applyUnifiedDiff(
  original: string,
  patch: string
): { ok: true; content: string } | { ok: false; error: string } {
  const lines = original.split(/\r?\n/);
  const patchLines = patch.split(/\r?\n/);
  let out = [...lines];
  let offset = 0;

  let i = 0;
  while (i < patchLines.length) {
    const m = /^@@\s+-(\d+)(?:,(\d+))?\s+\+(\d+)(?:,(\d+))?\s+@@/.exec(patchLines[i]);
    if (!m) {
      i++;
      continue;
    }
    const oldStart = Number(m[1]) - 1;
    i++;
    const remove: string[] = [];
    const add: string[] = [];
    while (i < patchLines.length && !patchLines[i].startsWith("@@")) {
      const pl = patchLines[i];
      if (pl.startsWith("---") || pl.startsWith("+++") || pl.startsWith("diff ")) {
        i++;
        continue;
      }
      if (pl.startsWith("-")) remove.push(pl.slice(1));
      else if (pl.startsWith("+")) add.push(pl.slice(1));
      else if (pl.startsWith(" ") || pl === "") {
        /* context — skip for simple apply */
      } else if (pl.startsWith("\\")) {
        /* No newline at end */
      }
      i++;
    }
    const at = oldStart + offset;
    // Verify context roughly: removed lines should match
    const slice = out.slice(at, at + remove.length);
    if (remove.length && slice.join("\n") !== remove.join("\n")) {
      // try fuzzy: find remove block nearby
      const needle = remove.join("\n");
      const hay = out.join("\n");
      const found = hay.indexOf(needle);
      if (found < 0) {
        return { ok: false, error: `hunk at line ${oldStart + 1} does not match file` };
      }
      const before = hay.slice(0, found);
      const lineAt = before.split(/\r?\n/).length - 1;
      out.splice(lineAt, remove.length, ...add);
      offset += add.length - remove.length;
      continue;
    }
    out.splice(at, remove.length, ...add);
    offset += add.length - remove.length;
  }
  return { ok: true, content: out.join("\n") };
}

export function localApplyPatch(
  root: string,
  args: Record<string, unknown>
): { ok: boolean; path?: string; bytes?: number; error?: string; created?: boolean; before?: string; after?: string } {
  const filePath = resolveInWorkspace(String(args.path || ""), root);
  const existed = fs.existsSync(filePath);
  let original = "";
  if (existed) {
    original = fs.readFileSync(filePath, "utf8");
  } else if (!args.old_string && (args.patch || args.diff)) {
    original = "";
  } else if (args.old_string) {
    return { ok: false, error: "file does not exist for search-replace" };
  }

  const applied = applyPatchToContent(original, args);
  if (!applied.ok) return { ok: false, error: applied.error };

  fs.mkdirSync(path.dirname(filePath), { recursive: true });
  fs.writeFileSync(filePath, applied.content, "utf8");
  return {
    ok: true,
    path: filePath,
    bytes: Buffer.byteLength(applied.content, "utf8"),
    created: !existed,
    before: original,
    after: applied.content,
  };
}
