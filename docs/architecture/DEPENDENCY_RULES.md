# Dependency rules & checks

## Layers

1. **Domain packages** (`packages/*`) — business logic; no FastAPI/ARQ/aiogram/provider SDK imports.
2. **Ports** (`ai_hub_core.ports`) — authz, audit, cost, timeout protocols.
3. **Adapters** (`ai_hub_core.adapters`) — SQL/role implementations of ports.
4. **Entrypoints** (`apps/*`) — compose use cases; wire adapters.

## Enforcement

```bash
python scripts/check_architecture.py
python -m pytest tests/test_architecture_boundaries.py -q
```

Rules live in `ai_hub_core.architecture.deps.ALLOWED_EDGES`.

## Data access

Table owners: `ai_hub_core.architecture.data_ownership.TABLE_OWNERS`.

Cross-module DB access is **forbidden**; call the owning facade (`TaskService`, `McpManager`, …).

## Public imports

Prefer:

```python
from ai_hub_tasks.api import TaskService
from ai_hub_core.api import AuthzPort, EventEnvelope
```

over deep internal modules.
