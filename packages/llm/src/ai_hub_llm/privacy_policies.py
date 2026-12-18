"""Inference privacy policies and data-classification gates (Stage 7).

Does not replace ``ai_hub_privacy.redaction`` — use that for log scrubbing.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any

from ai_hub_llm.inference.task_requirements import PrivacyClass


class InferencePrivacyPolicy(str, Enum):
    LOCAL_ONLY = "local_only"
    LOCAL_PREFERRED = "local_preferred"
    CLOUD_PREFERRED = "cloud_preferred"
    CLOUD_ONLY = "cloud_only"
    # Resolution scopes — resolved to one of the four above via project/task overrides
    PER_PROJECT = "per_project"
    PER_TASK = "per_task"


@dataclass
class PrivacyContext:
    """Resolved privacy for a single inference request."""

    policy: InferencePrivacyPolicy
    data_classification: PrivacyClass = PrivacyClass.INTERNAL
    allow_cloud_fallback: bool = False  # explicit grant for Local Preferred
    project_policy: InferencePrivacyPolicy | None = None
    task_policy: InferencePrivacyPolicy | None = None
    reason: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "policy": self.policy.value,
            "data_classification": self.data_classification.value,
            "allow_cloud_fallback": self.allow_cloud_fallback,
            "project_policy": self.project_policy.value if self.project_policy else None,
            "task_policy": self.task_policy.value if self.task_policy else None,
            "reason": self.reason,
        }


def resolve_privacy_policy(
    *,
    requested: InferencePrivacyPolicy | str = InferencePrivacyPolicy.CLOUD_PREFERRED,
    project_policy: InferencePrivacyPolicy | str | None = None,
    task_policy: InferencePrivacyPolicy | str | None = None,
    data_classification: PrivacyClass | str = PrivacyClass.INTERNAL,
    allow_cloud_fallback: bool = False,
) -> PrivacyContext:
    """
    Resolve effective policy. Precedence: task override → project override → requested.
    Restricted data never goes to cloud by default (forces Local Only unless already local).
    """
    def _as(p: InferencePrivacyPolicy | str | None) -> InferencePrivacyPolicy | None:
        if p is None:
            return None
        return p if isinstance(p, InferencePrivacyPolicy) else InferencePrivacyPolicy(str(p))

    req = _as(requested) or InferencePrivacyPolicy.CLOUD_PREFERRED
    proj = _as(project_policy)
    task = _as(task_policy)
    klass = (
        data_classification
        if isinstance(data_classification, PrivacyClass)
        else PrivacyClass(str(data_classification))
    )

    effective = req
    reason = "requested"
    if req == InferencePrivacyPolicy.PER_PROJECT:
        if proj is None or proj in {
            InferencePrivacyPolicy.PER_PROJECT,
            InferencePrivacyPolicy.PER_TASK,
        }:
            effective = InferencePrivacyPolicy.LOCAL_PREFERRED
            reason = "per_project_missing_default_local_preferred"
        else:
            effective = proj
            reason = "project_policy"
    elif req == InferencePrivacyPolicy.PER_TASK:
        if task is None or task in {
            InferencePrivacyPolicy.PER_PROJECT,
            InferencePrivacyPolicy.PER_TASK,
        }:
            effective = InferencePrivacyPolicy.LOCAL_PREFERRED
            reason = "per_task_missing_default_local_preferred"
        else:
            effective = task
            reason = "task_policy"
    elif task is not None and task not in {
        InferencePrivacyPolicy.PER_PROJECT,
        InferencePrivacyPolicy.PER_TASK,
    }:
        effective = task
        reason = "task_override"
    elif proj is not None and proj not in {
        InferencePrivacyPolicy.PER_PROJECT,
        InferencePrivacyPolicy.PER_TASK,
    }:
        effective = proj
        reason = "project_override"

    # Restricted: never cloud by default
    if klass == PrivacyClass.RESTRICTED and effective in {
        InferencePrivacyPolicy.CLOUD_ONLY,
        InferencePrivacyPolicy.CLOUD_PREFERRED,
        InferencePrivacyPolicy.LOCAL_PREFERRED,
    }:
        if effective == InferencePrivacyPolicy.LOCAL_PREFERRED and allow_cloud_fallback:
            # Still block restricted from cloud even with explicit fallback grant
            effective = InferencePrivacyPolicy.LOCAL_ONLY
            reason = f"{reason};restricted_forces_local_only"
        else:
            effective = InferencePrivacyPolicy.LOCAL_ONLY
            reason = f"{reason};restricted_forces_local_only"

    return PrivacyContext(
        policy=effective,
        data_classification=klass,
        allow_cloud_fallback=bool(allow_cloud_fallback)
        and effective == InferencePrivacyPolicy.LOCAL_PREFERRED
        and klass != PrivacyClass.RESTRICTED,
        project_policy=proj,
        task_policy=task,
        reason=reason,
    )


def cloud_inference_allowed(ctx: PrivacyContext) -> bool:
    """Whether any external (non-privacy_local) inference provider may be used."""
    if ctx.policy == InferencePrivacyPolicy.LOCAL_ONLY:
        return False
    if ctx.data_classification == PrivacyClass.RESTRICTED:
        return False
    if ctx.policy == InferencePrivacyPolicy.CLOUD_ONLY:
        return True
    if ctx.policy == InferencePrivacyPolicy.CLOUD_PREFERRED:
        return True
    if ctx.policy == InferencePrivacyPolicy.LOCAL_PREFERRED:
        return bool(ctx.allow_cloud_fallback)
    return False


def prefer_local_executor(ctx: PrivacyContext) -> bool:
    return ctx.policy in {
        InferencePrivacyPolicy.LOCAL_ONLY,
        InferencePrivacyPolicy.LOCAL_PREFERRED,
    }


def prefer_cloud_executor(ctx: PrivacyContext) -> bool:
    return ctx.policy in {
        InferencePrivacyPolicy.CLOUD_ONLY,
        InferencePrivacyPolicy.CLOUD_PREFERRED,
    }


@dataclass
class SafeLogFields:
    """Fields safe for diagnostic logs — never include prompts, tokens, or private code."""

    request_id: str = ""
    policy: str = ""
    data_classification: str = ""
    executor: str = ""
    provider: str = ""
    model_id: str = ""
    error_class: str = ""
    attempt: int = 0
    extra: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        # Strip any accidentally nested secrets-looking keys
        blocked = {"prompt", "messages", "content", "token", "api_key", "authorization", "code"}
        extra = {k: v for k, v in (d.pop("extra") or {}).items() if str(k).lower() not in blocked}
        d.update(extra)
        return d
