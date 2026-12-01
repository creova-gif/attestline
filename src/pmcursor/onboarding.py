"""Onboarding checklist — the activation funnel computed from real state.

``compute_onboarding`` answers "how far along is this org's evidence
chain" by reading the artifact store once and checking each funnel
step against durable state — nothing is asserted that isn't there:

1. ``feedback_ingested`` — at least one ``source`` artifact
   (``pmcursor artifacts ingest --file``)
2. ``requirement_created`` — at least one ``requirement``
3. ``evidence_linked`` — at least one ``artifact``-kind evidence link
4. ``evidence_verified`` — at least one link stamped ``verified_at``
   (``pmcursor artifacts link --verify --repo-root .``)
5. ``prioritized`` — at least one artifact with a computable RICE score
6. ``roadmap_planned`` — at least one ``roadmap_item``
7. ``release_scoped`` — at least one ``release``
8. ``decision_logged`` — at least one ``decision``
9. ``handed_off`` — at least one artifact whose ``attrs.handoff``
   records a ``dispatched`` outcome (``pmcursor handoff``)

``next_step`` is the first incomplete step; ``next_command`` is the
copy-paste hint for it. Steps report the artifact id that satisfied
them so the checklist doubles as a tour of the org's real graph.
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from .artifacts import Artifact, ArtifactStore
from .scoring import score_artifact


class OnboardingStep(BaseModel):
    key: str
    label: str
    done: bool
    detail: str = ""
    command: str = ""


class OnboardingStatus(BaseModel):
    org_id: str
    steps: list[OnboardingStep] = Field(default_factory=list)
    complete: int = 0
    total: int = 0
    next_step: str | None = None
    next_command: str = ""


def _first(arts: list[Artifact], kind: str) -> Artifact | None:
    for art in arts:
        if art.kind == kind:
            return art
    return None


def compute_onboarding(
    store: ArtifactStore, org_id: str
) -> OnboardingStatus:
    """Project the org's funnel progress from stored artifacts."""
    arts = store.list_artifacts(org_id)

    src = _first(arts, "source")
    req = _first(arts, "requirement")

    linked_id = ""
    verified_id = ""
    scored_id = ""
    roadmap_id = ""
    release_id = ""
    decision_id = ""
    handoff_id = ""

    for art in arts:
        if not linked_id and any(
            link.kind == "artifact" for link in art.links
        ):
            linked_id = art.artifact_id
        if not verified_id and any(
            link.verified_at for link in art.links
        ):
            verified_id = art.artifact_id
        if not scored_id:
            score = score_artifact(
                art.artifact_id,
                art.attrs,
                link_count=len(art.links),
                verified_links=sum(
                    1 for link in art.links if link.verified_at
                ),
            )
            if score.score is not None:
                scored_id = art.artifact_id
        if art.kind == "roadmap_item" and not roadmap_id:
            roadmap_id = art.artifact_id
        if art.kind == "release" and not release_id:
            release_id = art.artifact_id
        if art.kind == "decision" and not decision_id:
            decision_id = art.artifact_id
        if not handoff_id:
            handoff = art.attrs.get("handoff")
            if (
                isinstance(handoff, dict)
                and handoff.get("status") == "dispatched"
            ):
                handoff_id = art.artifact_id

    steps = [
        OnboardingStep(
            key="feedback_ingested",
            label="Ingest customer feedback as source artifacts",
            done=src is not None,
            detail=src.artifact_id if src else "",
            command="pmcursor artifacts ingest --file feedback.md",
        ),
        OnboardingStep(
            key="requirement_created",
            label="Turn feedback into a requirement",
            done=req is not None,
            detail=req.artifact_id if req else "",
            command="pmcursor artifacts create --kind requirement "
            "--title '...' --attr reach=.. --attr impact=.. "
            "--attr confidence=.. --attr effort=..",
        ),
        OnboardingStep(
            key="evidence_linked",
            label="Link the requirement to evidence",
            done=bool(linked_id),
            detail=linked_id,
            command="pmcursor artifacts link --artifact-id <id> "
            "--link-kind artifact --ref <evidence-id>",
        ),
        OnboardingStep(
            key="evidence_verified",
            label="Verify a link against the repo index",
            done=bool(verified_id),
            detail=verified_id,
            command="pmcursor artifacts link --artifact-id <id> "
            "--link-kind contract --ref src/file.py:10 --verify "
            "--repo-root .",
        ),
        OnboardingStep(
            key="prioritized",
            label="Score an artifact (RICE attrs complete)",
            done=bool(scored_id),
            detail=scored_id,
            command="pmcursor artifacts score --artifact-id <id>",
        ),
        OnboardingStep(
            key="roadmap_planned",
            label="Place work on the roadmap",
            done=bool(roadmap_id),
            detail=roadmap_id,
            command="pmcursor artifacts create --kind roadmap_item "
            "--title '...' --attr horizon=now",
        ),
        OnboardingStep(
            key="release_scoped",
            label="Scope a release to requirements",
            done=bool(release_id),
            detail=release_id,
            command="pmcursor artifacts create --kind release "
            "--title 'v1.0'",
        ),
        OnboardingStep(
            key="decision_logged",
            label="Record a product decision",
            done=bool(decision_id),
            detail=decision_id,
            command="pmcursor artifacts create --kind decision "
            "--title '...'",
        ),
        OnboardingStep(
            key="handed_off",
            label="Hand a requirement to engineering (Keelway)",
            done=bool(handoff_id),
            detail=handoff_id,
            command="pmcursor handoff <requirement-id>",
        ),
    ]

    complete = sum(1 for step in steps if step.done)
    nxt = next((step for step in steps if not step.done), None)
    return OnboardingStatus(
        org_id=org_id,
        steps=steps,
        complete=complete,
        total=len(steps),
        next_step=nxt.key if nxt else None,
        next_command=nxt.command if nxt else "",
    )
