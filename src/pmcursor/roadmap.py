"""Roadmap view — horizon-grouped roadmap items bound to releases.

A ``roadmap_item`` artifact declares ``attrs.horizon`` (``now`` /
``next`` / ``later``) and links to the ``requirement`` artifacts it
covers plus optionally a ``release`` artifact. ``compute_roadmap``
reads the org's roadmap items and projects them into a view model:

- ``horizon`` — normalized from attrs; missing/unknown values report
  ``unscheduled`` rather than guessing a bucket.
- ``release`` — the first ``artifact`` link resolving to a ``release``
  kind target (id + title), or ``None``.
- ``requirements`` — ``artifact`` links resolving to ``requirement``
  targets (id + title), preserving link order.
- ``score`` — RICE computed from the item's own attrs when complete,
  else ``None`` (missing factors listed, same honesty rule as M45).

Items sort by horizon order (now → next → later → unscheduled), then
descending score (unscored last), then title — deterministic output.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from .artifacts import Artifact, ArtifactStore
from .scoring import score_artifact

Horizon = Literal["now", "next", "later", "unscheduled"]

_HORIZON_ORDER: tuple[str, ...] = ("now", "next", "later", "unscheduled")
_KNOWN_HORIZONS = {"now", "next", "later"}


class RoadmapRequirementRef(BaseModel):
    artifact_id: str
    title: str


class RoadmapItemView(BaseModel):
    artifact_id: str
    title: str
    body: str = ""
    product: str = ""
    horizon: Horizon
    release_id: str | None = None
    release_title: str | None = None
    requirements: list[RoadmapRequirementRef] = Field(default_factory=list)
    score: float | None = None
    missing_factors: list[str] = Field(default_factory=list)
    link_count: int = 0
    verified_links: int = 0


class RoadmapView(BaseModel):
    org_id: str
    product: str = ""
    items: list[RoadmapItemView] = Field(default_factory=list)
    counts: dict[str, int] = Field(default_factory=dict)


def _horizon_of(art: Artifact) -> Horizon:
    raw = art.attrs.get("horizon")
    if isinstance(raw, str) and raw.strip().lower() in _KNOWN_HORIZONS:
        return raw.strip().lower()  # type: ignore[return-value]
    return "unscheduled"


def compute_roadmap(
    store: ArtifactStore,
    org_id: str,
    *,
    product: str = "",
) -> RoadmapView:
    """Project the org's roadmap items into a horizon-grouped view."""
    items = store.list_artifacts(
        org_id, kind="roadmap_item", product=product or None
    )

    views: list[RoadmapItemView] = []
    for art in items:
        release_id: str | None = None
        release_title: str | None = None
        requirements: list[RoadmapRequirementRef] = []
        seen: set[str] = set()
        for link in art.links:
            if link.kind != "artifact" or link.ref in seen:
                continue
            seen.add(link.ref)
            target = store.get_artifact(org_id, link.ref)
            if target is None:
                continue
            if target.kind == "release" and release_id is None:
                release_id = target.artifact_id
                release_title = target.title
            elif target.kind == "requirement":
                requirements.append(
                    RoadmapRequirementRef(
                        artifact_id=target.artifact_id, title=target.title
                    )
                )

        verified = sum(1 for link in art.links if link.verified_at)
        score = score_artifact(
            art.artifact_id,
            art.attrs,
            link_count=len(art.links),
            verified_links=verified,
        )
        views.append(
            RoadmapItemView(
                artifact_id=art.artifact_id,
                title=art.title,
                body=art.body,
                product=art.product,
                horizon=_horizon_of(art),
                release_id=release_id,
                release_title=release_title,
                requirements=requirements,
                score=score.score,
                missing_factors=score.missing,
                link_count=len(art.links),
                verified_links=verified,
            )
        )

    views.sort(
        key=lambda v: (
            _HORIZON_ORDER.index(v.horizon),
            -(v.score if v.score is not None else -1.0),
            v.title,
        )
    )
    counts: dict[str, int] = {}
    for v in views:
        counts[v.horizon] = counts.get(v.horizon, 0) + 1
    return RoadmapView(org_id=org_id, product=product, items=views, counts=counts)
