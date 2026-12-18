"""Architecture dependency rules for the modular monolith."""

from ai_hub_core.architecture.deps import (
    ALLOWED_EDGES,
    FORBIDDEN_INFRA_IN_DOMAIN,
    PACKAGE_OWNERS,
    check_import_graph,
    scan_package_imports,
)

__all__ = [
    "ALLOWED_EDGES",
    "FORBIDDEN_INFRA_IN_DOMAIN",
    "PACKAGE_OWNERS",
    "check_import_graph",
    "scan_package_imports",
]
