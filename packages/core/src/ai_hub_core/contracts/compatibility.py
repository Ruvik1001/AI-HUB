"""Backwards-compatibility helpers for schema_version strings."""

from __future__ import annotations


class CompatibilityError(ValueError):
    pass


def _major(version: str) -> int:
    head = (version or "1").split(".", 1)[0]
    if not head.isdigit():
        raise CompatibilityError(f"invalid schema_version: {version!r}")
    return int(head)


def assert_compatible(producer_version: str, consumer_min_version: str = "1") -> None:
    """Consumers accept same major; reject higher major without migration."""
    p = _major(producer_version)
    c = _major(consumer_min_version)
    if p < c:
        raise CompatibilityError(
            f"producer schema_version {producer_version} below consumer min {consumer_min_version}"
        )
    if p > c:
        raise CompatibilityError(
            f"producer schema_version {producer_version} major ahead of consumer {consumer_min_version}"
        )
