"""Decision log — lifecycle and supersession for ``decision`` artifacts.

A decision artifact records a choice; this module gives the record a
lifecycle. Status lives in ``attrs["status"]``:

- ``proposed`` — under discussion, not yet binding
- ``accepted`` — the standing decision (default when undeclared)
- ``superseded`` — replaced by a newer decision
- ``deprecated`` — withdrawn without replacement

``supersede_decision`` performs the transition atomically-ish: it marks
the old decision superseded, points it at its successor, accepts the
successor when it was only proposed, and records the edge as an
``artifact`` evidence link — so the supersession itself is graph data,
not a side channel. Cycles are rejected.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from .artifacts import Artifact, ArtifactStore, ArtifactStoreError, EvidenceLink

DecisionStatus = Literal["proposed", "accepted", "superseded", "deprecated"]

DECISION_STATUSES: tuple[str, ...] = (
    "proposed",
    "accepted",
    "superseded",
    "deprecated",
)

_DEFAULT_STATUS: DecisionStatus = "accepted"
_MAX_CHAIN = 50


class DecisionEntry(BaseModel):
    """One decision with its resolved lifecycle position."""

    artifact_id: str
    title: str
    status: DecisionStatus
    product: str = ""
    superseded_by: str | None = None
    supersedes: list[str] = Field(default_factory=list)
    decided_at: str = ""
    link_count: int = 0
    verified_links: int = 0


class DecisionLog(BaseModel):
    """The org's decision history, current decisions first-class."""

    org_id: str
    entries: list[DecisionEntry] = Field(default_factory=list)
    current: list[DecisionEntry] = Field(default_factory=list)
    historical: list[DecisionEntry] = Field(default_factory=list)
    counts: dict[str, int] = Field(default_factory=dict)


def _status_of(art: Artifact) -> DecisionStatus:
    raw = art.attrs.get("status")
    if isinstance(raw, str) and raw in DECISION_STATUSES:
        return raw  # type: ignore[return-value]
    return _DEFAULT_STATUS


def _require_decision(
    store: ArtifactStore, org_id: str, artifact_id: str
) -> Artifact:
    art = store.get_artifact(org_id, artifact_id)
    if art is None:
        raise ArtifactStoreError(f"artifact {artifact_id!r} not found")
    if art.kind != "decision":
        raise ArtifactStoreError(
            f"artifact {artifact_id!r} is kind={art.kind!r}, not decision"
        )
    return art


def _merged_attrs(art: Artifact, **updates: Any) -> dict[str, Any]:
    return {**art.attrs, **updates}


def supersede_decision(
    store: ArtifactStore,
    org_id: str,
    artifact_id: str,
    superseded_by_id: str,
) -> tuple[Artifact, Artifact]:
    """Mark ``artifact_id`` superseded by ``superseded_by_id``.

    Returns ``(old, new)`` artifacts after mutation. Raises
    ``ArtifactStoreError`` for missing artifacts, non-decision kinds,
    self-supersession, superseding with an already-superseded decision,
    or a supersession cycle.
    """
    if artifact_id == superseded_by_id:
        raise ArtifactStoreError("a decision cannot supersede itself")

    old = _require_decision(store, org_id, artifact_id)
    new = _require_decision(store, org_id, superseded_by_id)

    if _status_of(old) == "superseded":
        raise ArtifactStoreError(
            f"decision {artifact_id!r} is already superseded"
        )
    if _status_of(new) == "superseded":
        raise ArtifactStoreError(
            f"decision {superseded_by_id!r} is itself superseded — "
            "supersede with the current decision instead"
        )

    # Cycle check: walk the successor chain from `new`; if it reaches
    # `old`, accepting this edge would close a loop.
    cursor = new
    for _ in range(_MAX_CHAIN):
        succ = cursor.attrs.get("superseded_by")
        if not isinstance(succ, str) or not succ:
            break
        if succ == artifact_id:
            raise ArtifactStoreError(
                "supersession cycle detected — decisions already form a chain"
            )
        cursor = _require_decision(store, org_id, succ)
    else:
        raise ArtifactStoreError("supersession chain too deep to verify")

    updated_old = store.update_artifact(
        org_id,
        artifact_id,
        attrs=_merged_attrs(
            old, status="superseded", superseded_by=superseded_by_id
        ),
    )
    if _status_of(new) == "proposed":
        updated_new = store.update_artifact(
            org_id,
            superseded_by_id,
            attrs=_merged_attrs(new, status="accepted"),
        )
    else:
        updated_new = new
    if updated_old is None or updated_new is None:
        raise ArtifactStoreError("decision update failed")

    linked = store.add_link(
        org_id,
        artifact_id,
        EvidenceLink(
            kind="artifact",
            ref=superseded_by_id,
            note="superseded by",
        ),
    )
    return (linked or updated_old), updated_new


def decision_log(
    store: ArtifactStore, org_id: str, *, product: str = ""
) -> DecisionLog:
    """List decision artifacts with resolved lifecycle and chains."""
    arts = store.list_artifacts(
        org_id, kind="decision", product=product or None
    )
    by_id = {a.artifact_id: a for a in arts}
    supersedes: dict[str, list[str]] = {}
    for art in arts:
        succ = art.attrs.get("superseded_by")
        if isinstance(succ, str) and succ in by_id:
            supersedes.setdefault(succ, []).append(art.artifact_id)

    entries: list[DecisionEntry] = []
    for art in arts:
        status = _status_of(art)
        succ = art.attrs.get("superseded_by")
        entries.append(
            DecisionEntry(
                artifact_id=art.artifact_id,
                title=art.title,
                status=status,
                product=art.product,
                superseded_by=(
                    succ if isinstance(succ, str) and succ in by_id else None
                ),
                supersedes=sorted(supersedes.get(art.artifact_id, [])),
                decided_at=str(art.attrs.get("decided_at", "")),
                link_count=len(art.links),
                verified_links=sum(
                    1 for l in art.links if l.verified_at
                ),
            )
        )

    current = [e for e in entries if e.status != "superseded"]
    historical = [e for e in entries if e.status == "superseded"]
    counts: dict[str, int] = {}
    for e in entries:
        counts[e.status] = counts.get(e.status, 0) + 1

    return DecisionLog(
        org_id=org_id,
        entries=entries,
        current=current,
        historical=historical,
        counts=counts,
    )
