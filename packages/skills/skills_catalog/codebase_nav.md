# Skill: Codebase navigation (grep-first)

Find code the way Cursor/Codex do — search, don't invent the tree.

## Process
1. **Locate with tools first** — call `local_glob` (by filename) and/or `local_grep` (by symbol/string). Prefer several patterns in parallel over walking with `local_list`.
2. Use `local_tree` only for a compact orientation (depth 2–3). Never dump the whole repo via repeated `local_list`.
3. `local_read` only the hit files (or nearby modules). Do not guess paths.
4. State a plan in ≤5 bullets, then edit with `local_apply_patch` (preferred) or `local_write`.
5. After edits, list changed paths; the user can Accept/Reject diffs in VS Code.

## Parallelism
Independent grep/glob/read calls in one turn are encouraged — Hub runs read-only tools concurrently.

## Forbidden
- Inventing directory listings or file contents
- Exploring only via shell `find`/`dir` when `local_grep`/`local_glob` exist
- Claiming a file path without reading or grepping it first

## Triggers
код, file, repo, репа, найди, where, implement, bug, баг, path, module, class, function
