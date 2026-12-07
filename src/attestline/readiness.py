"""Release readiness — evidence verdicts for a scoped requirement set.

A ``release`` artifact scopes requirements through ``artifact``-kind
evidence links. Readiness composes the M42/M46 primitives: every linked
requirement's edges are re-validated with ``check_link_freshness`` so the
report reflects *current* evidence state, and its RICE score is reported
alongside — evidence strength and declared priority stay separate axes.

Nothing is inferred: a requirement with no evidence links reports
``no_evidence``, never a guessed verdict.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

from .artifacts import (
    Artifact,
    ArtifactStore,
    check_link_freshness,
)
from .models import RepoMap
from .scoring import score_artifact

ReadinessStatus = Literal["ready", "at_risk", "no_evidence"]
ReadinessVerdict = Literal["ready", "at_risk", "not_ready", "no_scope"]


class RequirementReadiness(BaseModel):
    """One scoped requirement's evidence verdict."""

    artifact_id: str
    title: str
    status: ReadinessStatus
    verified_links: int = 0
    stale_links: int = 0
    inferred_links: int = 0
    unverifiable_links: int = 0
    unknown_links: int = 0
    link_count: int = 0
    score: float | None = None
    missing_factors: list[str] = Field(default_factory=list)


class ReadinessReport(BaseModel):
    """Aggregate readiness for a release (or any scoping artifact)."""

    artifact_id: str
    title: str
    kind: str
    verdict: ReadinessVerdict
    requirements: list[RequirementReadiness] = Field(default_factory=list)
    counts: dict[str, int] = Field(default_factory=dict)


def _status_for(counts: dict[str, int]) -> ReadinessStatus:
    if counts.get("link_count", 0) == 0:
        return "no_evidence"
    if counts.get("verified", 0) > 0 and counts.get("stale", 0) == 0:
        return "ready"
    return "at_risk"


def compute_readiness(
    store: ArtifactStore,
    org_id: str,
    artifact: Artifact,
    *,
    repo_map: RepoMap | None = None,
    repo_root: Path | None = None,
) -> ReadinessReport:
    """Score a scoping artifact's linked requirements for release.

    Scope = ``artifact``-kind links on ``artifact`` that resolve to
    ``requirement`` artifacts in the same org. Links to missing or
    non-requirement targets are skipped — they can't scope a release.
    """
    requirements: list[RequirementReadiness] = []
    seen: set[str] = set()
    for link in artifact.links:
        if link.kind != "artifact" or link.ref in seen:
            continue
        seen.add(link.ref)
        target = store.get_artifact(org_id, link.ref)
        if target is None or target.kind != "requirement":
            continue

        counts = {
            "verified": 0,
            "stale": 0,
            "inferred": 0,
            "unverifiable": 0,
            "unknown": 0,
            "link_count": len(target.links),
        }
        for tlink in target.links:
            freshness = check_link_freshness(
                store,
                org_id,
                tlink,
                repo_map=repo_map,
                repo_root=repo_root,
            )
            counts[freshness.status] += 1

        score = score_artifact(
            target.artifact_id,
            target.attrs,
            link_count=counts["link_count"],
            verified_links=counts["verified"],
        )
        requirements.append(
            RequirementReadiness(
                artifact_id=target.artifact_id,
                title=target.title,
                status=_status_for(counts),
                verified_links=counts["verified"],
                stale_links=counts["stale"],
                inferred_links=counts["inferred"],
                unverifiable_links=counts["unverifiable"],
                unknown_links=counts["unknown"],
                link_count=counts["link_count"],
                score=score.score,
                missing_factors=score.missing,
            )
        )

    status_counts: dict[str, int] = {}
    for req in requirements:
        status_counts[req.status] = status_counts.get(req.status, 0) + 1

    if not requirements:
        verdict: ReadinessVerdict = "no_scope"
    elif status_counts.get("no_evidence", 0) > 0:
        verdict = "not_ready"
    elif status_counts.get("at_risk", 0) > 0:
        verdict = "at_risk"
    else:
        verdict = "ready"

    return ReadinessReport(
        artifact_id=artifact.artifact_id,
        title=artifact.title,
        kind=artifact.kind,
        verdict=verdict,
        requirements=requirements,
        counts=status_counts,
    )


def readiness_payload(report: ReadinessReport) -> dict[str, Any]:
    """JSON-friendly dump used by CLI output."""
    return report.model_dump(mode="json")
