"""Alert definitions, deduplication, severity routing, maintenance windows."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from ai_hub_core.observability.sanitize import sanitize_attributes


@dataclass
class AlertRule:
    id: str
    severity: str  # info|warning|critical
    summary: str
    expr: str
    for_seconds: int = 300
    runbook: str = ""
    labels: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "severity": self.severity,
            "summary": self.summary,
            "expr": self.expr,
            "for_seconds": self.for_seconds,
            "runbook": self.runbook,
            "labels": dict(self.labels),
        }


@dataclass
class MaintenanceWindow:
    id: str
    starts_at: float
    ends_at: float
    match_labels: dict[str, str] = field(default_factory=dict)
    reason: str = ""

    def active(self, *, now: float | None = None) -> bool:
        ts = now if now is not None else time.time()
        return self.starts_at <= ts < self.ends_at


@dataclass
class FiredAlert:
    fingerprint: str
    rule_id: str
    severity: str
    summary: str
    runbook: str
    first_at: float
    last_at: float
    count: int = 1
    silenced: bool = False


class AlertManager:
    """In-process alert fatigue controls — export rules for Prometheus/Alertmanager too."""

    def __init__(self) -> None:
        self.rules: list[AlertRule] = []
        self.windows: list[MaintenanceWindow] = []
        self._fired: dict[str, FiredAlert] = {}
        self.dedup_window_sec = 600
        self.routes: dict[str, list[str]] = {
            "critical": ["pager", "slack-ops"],
            "warning": ["slack-ops"],
            "info": ["slack-ops-low"],
        }

    def load_rules(self, path: Path) -> None:
        raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        rules = raw.get("alerts") if isinstance(raw, dict) else raw
        out: list[AlertRule] = []
        for r in rules or []:
            if not isinstance(r, dict):
                continue
            out.append(
                AlertRule(
                    id=str(r["id"]),
                    severity=str(r.get("severity") or "warning"),
                    summary=str(r.get("summary") or r["id"]),
                    expr=str(r.get("expr") or ""),
                    for_seconds=int(r.get("for_seconds") or 300),
                    runbook=str(r.get("runbook") or ""),
                    labels=dict(r.get("labels") or {}),
                )
            )
        self.rules = out

    def in_maintenance(self, labels: dict[str, str], *, now: float | None = None) -> bool:
        for w in self.windows:
            if not w.active(now=now):
                continue
            if all(labels.get(k) == v for k, v in w.match_labels.items()):
                return True
        return False

    def fire(
        self,
        rule_id: str,
        *,
        summary: str | None = None,
        labels: dict[str, str] | None = None,
        now: float | None = None,
    ) -> FiredAlert | None:
        ts = now if now is not None else time.time()
        rule = next((r for r in self.rules if r.id == rule_id), None)
        if not rule:
            rule = AlertRule(id=rule_id, severity="warning", summary=summary or rule_id, expr="")
        labs = {**rule.labels, **(labels or {})}
        if self.in_maintenance(labs, now=ts):
            return None
        fp = f"{rule.id}:" + ",".join(f"{k}={v}" for k, v in sorted(labs.items()))
        existing = self._fired.get(fp)
        if existing and (ts - existing.last_at) < self.dedup_window_sec:
            existing.last_at = ts
            existing.count += 1
            return existing
        alert = FiredAlert(
            fingerprint=fp,
            rule_id=rule.id,
            severity=rule.severity,
            summary=summary or rule.summary,
            runbook=rule.runbook,
            first_at=ts,
            last_at=ts,
        )
        self._fired[fp] = alert
        return alert

    def route(self, severity: str) -> list[str]:
        return list(self.routes.get(severity, self.routes["info"]))

    def active_alerts(self) -> list[dict[str, Any]]:
        return [
            sanitize_attributes(
                {
                    "fingerprint": a.fingerprint,
                    "rule_id": a.rule_id,
                    "severity": a.severity,
                    "summary": a.summary,
                    "runbook": a.runbook,
                    "count": a.count,
                    "routes": self.route(a.severity),
                    "first_at": a.first_at,
                    "last_at": a.last_at,
                }
            )
            for a in self._fired.values()
            if not a.silenced
        ]


ALERTS = AlertManager()
