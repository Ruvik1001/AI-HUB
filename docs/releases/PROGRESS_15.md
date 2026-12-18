# PROGRESS — Prompt 15 (Architecture boundaries, scalable processes, deployment)

| Field | Value |
|-------|--------|
| Date (UTC) | 2026-12-18 |
| Prompt | user PROMPT 15 |
| Status | **DONE_WITH_LIMITATIONS** |
| Compose up/down/upgrade on disposable staging | **NOT RUN** |
| Worker scaling / external DB live | **NOT RUN** |
| HA / Helm | **Not implemented** (documented) |
| Push | not performed (Rule 10) |
| Baseline HEAD | `e2229db` (dirty; prompts 00–15 uncommitted) |

## Scope

Align Hub with architecture target: package boundaries, worker pools, single-host vs split-workers deploy, external infra, migrate locking — without inventing microservices or HA.

## Findings

| Item | Result |
|------|--------|
| Package cycle `tasks` ↔ `integrations` | **Fixed** — secret_box → core; github handler registered from integrations |
| `check_architecture.py` | Must be green after fix |
| Docker socket on API | **Confirmed absent** in Compose |
| HA / Kubernetes | Explicitly **not shipped** |
| G-14 | **Partial** — configs ready; staging drills NOT RUN |

## Implemented

- `docs/architecture/ARCHITECTURE_TARGET.md` (+ ru), `SERVICE_EXTRACTION.md`, `TOPOLOGY_AND_SIZING.md`
- Worker role `coding`; scale/remote compose; resource limits; external-infra overlay; workers-remote
- Migrate Postgres advisory lock (`migrate_lock_busy`)
- Ansible `upgrade.yml`; DEPLOYMENT/MIGRATIONS updates; digest/env examples
- Architecture cycle break + handler registration on API/worker startup

## Tests

| Command | Result |
|---------|--------|
| `python scripts/check_architecture.py` | **OK** (0 violations) |
| `pytest tests/test_deployment_config.py tests/test_architecture_boundaries.py tests/test_github_issue_draft_pr.py -q` | **27 passed** |
| Fresh install / upgrade / rollback staging | **NOT RUN** |
| Image digest verify / network isolation live | **NOT RUN** |

## Known limitations

- Compose `deploy.resources` advisory outside Swarm/K8s
- Object storage = volume / shared FS docs — no mandatory MinIO service
- Sizing numbers unmeasured (Prompt 13 load NOT RUN)
- Ansible inventory still operator-supplied

## Acceptance residual

Operator can follow single-host + split-workers docs without source edits; live multi-host rehearsal remains **NOT RUN**.
