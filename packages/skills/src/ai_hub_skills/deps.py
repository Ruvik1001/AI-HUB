"""Skill dependency resolution — version pins, cycle and conflict detection."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable


@dataclass
class DepRef:
    skill_id: str
    version: str | None = None  # None = any installed version

    @classmethod
    def parse(cls, raw: str) -> DepRef:
        s = (raw or "").strip()
        if "@" in s:
            sid, ver = s.split("@", 1)
            return cls(skill_id=sid.strip(), version=ver.strip() or None)
        return cls(skill_id=s, version=None)


@dataclass
class DepResolution:
    ok: bool
    order: list[str] = field(default_factory=list)  # topological (deps first)
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def _semver_tuple(v: str) -> tuple[int, ...]:
    core = (v or "0.0.0").split("+", 1)[0].split("-", 1)[0]
    parts: list[int] = []
    for p in core.split("."):
        try:
            parts.append(int(p))
        except ValueError:
            parts.append(0)
    while len(parts) < 3:
        parts.append(0)
    return tuple(parts[:3])


def versions_compatible(have: str, want: str | None) -> bool:
    if not want:
        return True
    # Exact match or want is prefix MAJOR.MINOR when have is longer
    if have == want:
        return True
    # Allow patch drift when want is MAJOR.MINOR.x style ending with .x — not used; exact only for honesty
    return _semver_tuple(have) == _semver_tuple(want)


def resolve_dependencies(
    root_ids: Iterable[str],
    *,
    manifests: dict[str, object],
    get_deps=None,
    get_version=None,
    get_id=None,
) -> DepResolution:
    """DFS topo-sort with cycle detection. ``manifests`` values expose .id/.version/.dependencies
    or pass getters.
    """

    def _id(m: object) -> str:
        if get_id:
            return str(get_id(m))
        return str(getattr(m, "id", ""))

    def _ver(m: object) -> str:
        if get_version:
            return str(get_version(m))
        return str(getattr(m, "version", "0.0.0"))

    def _deps(m: object) -> list[str]:
        if get_deps:
            return list(get_deps(m) or [])
        return list(getattr(m, "dependencies", None) or [])

    by_id = {_id(m): m for m in manifests.values() if _id(m)}
    errors: list[str] = []
    warnings: list[str] = []
    order: list[str] = []
    visiting: set[str] = set()
    done: set[str] = set()
    version_claims: dict[str, str] = {}

    def visit(sid: str, *, required_version: str | None = None) -> None:
        if sid in done:
            if required_version and sid in version_claims:
                if not versions_compatible(version_claims[sid], required_version):
                    errors.append(
                        f"version_conflict:{sid}:have={version_claims[sid]}:want={required_version}"
                    )
            return
        if sid in visiting:
            errors.append(f"dependency_cycle:{sid}")
            return
        if sid not in by_id:
            errors.append(f"missing_dependency:{sid}")
            return
        m = by_id[sid]
        have = _ver(m)
        if required_version and not versions_compatible(have, required_version):
            errors.append(f"version_mismatch:{sid}:have={have}:want={required_version}")
            return
        if sid in version_claims and version_claims[sid] != have:
            errors.append(f"version_conflict:{sid}")
            return
        version_claims[sid] = have
        visiting.add(sid)
        for raw in _deps(m):
            ref = DepRef.parse(raw)
            visit(ref.skill_id, required_version=ref.version)
        visiting.discard(sid)
        done.add(sid)
        order.append(sid)

    for rid in root_ids:
        ref = DepRef.parse(rid)
        visit(ref.skill_id, required_version=ref.version)

    # Unique preserve order
    seen: set[str] = set()
    uniq: list[str] = []
    for x in order:
        if x not in seen:
            seen.add(x)
            uniq.append(x)

    return DepResolution(ok=not errors, order=uniq, errors=errors, warnings=warnings)
