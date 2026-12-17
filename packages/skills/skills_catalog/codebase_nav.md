# Skill: Codebase navigation (multi-angle search)

Find code the way Cursor/Codex do — search from several angles, don't invent the tree, don't stop after one empty hit.

## Process
1. **Decompose the ask** into concepts (e.g. «композ для графаны» → compose/docker-compose **and** grafana/monitoring).
2. **Filename pass** — several `local_glob` in parallel:
   - compose → `**/docker-compose*.yml`, `**/docker-compose*.yaml`, `**/compose*.yml`, `**/compose*.yaml`, `**/*compose*`
   - service name → `**/*grafana*`, `**/*<name>*`
3. **Content pass** — several `local_grep` in parallel (one pattern ≠ enough):
   - each concept separately + combined when useful
   - add `glob` like `**/*compose*.yml` or `**/*.{yml,yaml}` when looking for compose services
4. **Orient** — `local_tree` depth 2–3 on promising parents (monitoring/, deploy/, docker/, observability/).
5. **`local_read`** only the top hits; quote path + short evidence.
6. If still empty — broaden synonyms / parent dirs once more, then say not found.

## Parallelism
Independent grep/glob/read/tree calls in one turn are required for find tasks — Hub runs read-only tools concurrently.

## Forbidden
- Single-keyword grep as the whole strategy («grafana» only when user asked for compose)
- Inventing directory listings or file contents
- Exploring only via shell `find`/`dir` when `local_grep`/`local_glob` exist
- Claiming a path without reading or grepping it first
- «Не найдено» after one empty tool result

## Triggers
код, file, repo, репа, найди, where, compose, композ, docker, config, implement, bug, баг, path, module
