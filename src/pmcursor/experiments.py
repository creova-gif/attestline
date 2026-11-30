"""Experiment binding — declared flags/metrics verified against the repo.

An ``experiment`` artifact declares its rollout gate and success metrics
in ``attrs``:

- ``flag_key`` — the feature flag gating the experiment
- ``metrics`` — telemetry event names measuring the outcome
  (``primary_metric`` is accepted as a single-metric shorthand)

``compute_experiment`` resolves those declarations against *current*
repository state — flag call sites via ``extract_feature_flags`` and
metric events via the repo index's telemetry contracts — and reports
what is actually bound. Nothing is asserted: an experiment whose flag
has no call site, or whose metric was never instrumented, says so.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

from .artifacts import Artifact
from .feature_flags import extract_feature_flags
from .models import RepoMap

ExperimentStatus = Literal["bound", "partial", "unbound", "unknown"]


class ExperimentReport(BaseModel):
    """Verified binding state for one experiment artifact."""

    artifact_id: str
    title: str
    kind: str
    status: ExperimentStatus
    flag_key: str | None = None
    flag_sites: list[str] = Field(default_factory=list)
    metrics: list[str] = Field(default_factory=list)
    metrics_indexed: list[str] = Field(default_factory=list)
    metrics_missing: list[str] = Field(default_factory=list)
    detail: str = ""


def _declared_metrics(attrs: dict[str, Any]) -> list[str]:
    raw = attrs.get("metrics")
    if isinstance(raw, str):
        return [m.strip() for m in raw.split(",") if m.strip()]
    if isinstance(raw, list):
        return [str(m).strip() for m in raw if str(m).strip()]
    single = attrs.get("primary_metric")
    return [str(single).strip()] if single else []


def compute_experiment(
    artifact: Artifact,
    *,
    repo_map: RepoMap | None = None,
    repo_root: Path | None = None,
) -> ExperimentReport:
    """Verify an experiment artifact's declared bindings.

    Verification runs against ``repo_root`` (flag call sites via
    ``extract_feature_flags``) and ``repo_map`` (indexed telemetry
    events). Without ``repo_root`` the report is ``unknown`` — declared
    bindings are never assumed.
    """
    flag_key_raw = artifact.attrs.get("flag_key")
    flag_key = str(flag_key_raw).strip() if flag_key_raw else None
    metrics = _declared_metrics(artifact.attrs)

    base = ExperimentReport(
        artifact_id=artifact.artifact_id,
        title=artifact.title,
        kind=artifact.kind,
        status="unbound",
        flag_key=flag_key,
        metrics=metrics,
    )

    if not flag_key and not metrics:
        return base.model_copy(
            update={"detail": "no flag_key or metrics declared in attrs"}
        )
    if repo_root is None:
        return base.model_copy(
            update={
                "status": "unknown",
                "detail": "repo_root required to verify bindings",
            }
        )

    flag_sites: list[str] = []
    if flag_key:
        flag_sites = [
            c.citation
            for c in extract_feature_flags(repo_root)
            if c.flag_key == flag_key
        ]

    indexed = (
        {t.event_name for t in repo_map.telemetry}
        if repo_map is not None
        else set()
    )
    metrics_indexed = [m for m in metrics if m in indexed]
    metrics_missing = [m for m in metrics if m not in indexed]

    flag_found = bool(flag_sites)
    all_metrics_ok = bool(metrics) and not metrics_missing

    if flag_found and all_metrics_ok:
        status: ExperimentStatus = "bound"
        detail = "flag site and all metrics verified in repo"
    elif flag_found:
        status = "partial"
        detail = (
            "flag site verified; "
            + (
                f"metrics not indexed: {', '.join(metrics_missing)}"
                if metrics_missing
                else "no metrics declared"
            )
        )
    else:
        # No flag call site means no rollout gate — the experiment
        # cannot ship even if its metrics happen to be indexed.
        status = "unbound"
        parts = []
        if flag_key:
            parts.append(f"flag {flag_key!r} has no call site in repo")
        if metrics_indexed:
            parts.append(
                f"metrics indexed but ungated: {', '.join(metrics_indexed)}"
            )
        if metrics_missing:
            parts.append(f"metrics not indexed: {', '.join(metrics_missing)}")
        detail = "; ".join(parts) or "declared bindings not verifiable"

    return base.model_copy(
        update={
            "status": status,
            "flag_sites": flag_sites,
            "metrics_indexed": metrics_indexed,
            "metrics_missing": metrics_missing,
            "detail": detail,
        }
    )
