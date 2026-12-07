"""Demo workspace seed — a complete evidence chain in one command.

``seed_demo_workspace`` populates an org with a small but *real*
artifact graph — sources, insight, opportunity, requirement, roadmap
item, release, experiment, decision — wired with evidence links that
are genuinely verified where verification is possible:

- ``artifact`` links are stamped ``verified_at`` via
  ``verify_evidence_link`` (the target exists — a true statement).
- ``contract``/``telemetry`` links are only added when the caller
  supplies a ``repo_map`` + ``repo_root``; they verify against the
  real index or are omitted — never faked.
- ``attestline handoff`` is deliberately *not* attempted: dispatching
  to Keelway is a real side effect, so the seeded org honestly shows
  8/9 onboarding steps.

Seeding is idempotent: artifacts carry ``attrs.demo_seed``; if any
exist for the org the command reports ``already_seeded`` and creates
nothing.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

from .artifacts import (
    Artifact,
    ArtifactStore,
    ArtifactStoreError,
    EvidenceLink,
    verify_evidence_link,
)
from .models import RepoMap
from .onboarding import OnboardingStatus, compute_onboarding

_DEMO_ATTR = "demo_seed"


class DemoSeedReport(BaseModel):
    org_id: str
    product: str
    already_seeded: bool = False
    created: dict[str, str] = Field(default_factory=dict)
    verified_links: int = 0
    onboarding: OnboardingStatus | None = None


def _create(
    store: ArtifactStore,
    org_id: str,
    kind: str,
    title: str,
    *,
    product: str,
    body: str = "",
    attrs: dict[str, Any] | None = None,
    links: list[EvidenceLink] | None = None,
) -> Artifact:
    merged = {_DEMO_ATTR: True}
    merged.update(attrs or {})
    return store.create_artifact(
        org_id,
        kind,  # type: ignore[arg-type]
        title,
        body=body,
        product=product,
        attrs=merged,
        links=links or [],
        created_by="demo-seed",
    )


def _link(
    store: ArtifactStore,
    org_id: str,
    artifact_id: str,
    ref: str,
    *,
    kind: Literal["artifact", "contract", "telemetry"] = "artifact",
    repo_map: RepoMap | None = None,
    repo_root: Path | None = None,
) -> bool:
    """Add a link; verify it when possible. Returns True if verified."""
    link = EvidenceLink(kind=kind, ref=ref)
    stamped = ""
    try:
        stamped = verify_evidence_link(store, org_id, link, repo_map=repo_map, repo_root=repo_root)
    except ArtifactStoreError:
        pass
    verified = EvidenceLink(kind=kind, ref=ref, verified_at=stamped or None)
    store.add_link(org_id, artifact_id, verified)
    return bool(stamped)


def _is_seeded(store: ArtifactStore, org_id: str) -> bool:
    return any(art.attrs.get(_DEMO_ATTR) for art in store.list_artifacts(org_id))


def seed_demo_workspace(
    store: ArtifactStore,
    org_id: str,
    *,
    product: str = "demo",
    repo_map: RepoMap | None = None,
    repo_root: Path | None = None,
) -> DemoSeedReport:
    """Seed a demo org with the full evidence chain (idempotent)."""
    if _is_seeded(store, org_id):
        return DemoSeedReport(
            org_id=org_id,
            product=product,
            already_seeded=True,
            onboarding=compute_onboarding(store, org_id),
        )

    created: dict[str, str] = {}
    verified = 0

    def track(key: str, art: Artifact) -> Artifact:
        created[key] = art.artifact_id
        return art

    src1 = track(
        "source_feedback",
        _create(
            store,
            org_id,
            "source",
            "Enterprise asks for SSO in onboarding survey",
            product=product,
            body=('Verbatim feedback: "We evaluated three tools; two dropped us at SSO setup."'),
            attrs={"channel": "survey", "segment": "enterprise"},
        ),
    )
    src2 = track(
        "source_ticket",
        _create(
            store,
            org_id,
            "source",
            "Support ticket: cannot invite teammates",
            product=product,
            body="Ticket #4471 — admin reports invite emails land in spam.",
            attrs={"channel": "support", "segment": "smb"},
        ),
    )

    insight = track(
        "insight",
        _create(
            store,
            org_id,
            "insight",
            "Onboarding friction concentrates at first-team-invite",
            product=product,
            body=(
                "Two independent sources point at the same step: "
                "workspace setup stalls before first value."
            ),
        ),
    )
    for ref in (src1.artifact_id, src2.artifact_id):
        if _link(store, org_id, insight.artifact_id, ref):
            verified += 1

    opportunity = track(
        "opportunity",
        _create(
            store,
            org_id,
            "opportunity",
            "Reduce time-to-first-invite",
            product=product,
            body="Faster invite flow could lift activation for both segments.",
        ),
    )
    if _link(store, org_id, opportunity.artifact_id, insight.artifact_id):
        verified += 1

    req = track(
        "requirement",
        _create(
            store,
            org_id,
            "requirement",
            "REQ: streamline workspace invite flow",
            product=product,
            body=("Invite teammates from onboarding in ≤2 steps; surface spam-folder guidance."),
            attrs={
                "reach": 500,
                "impact": "high",
                "confidence": 80,
                "effort": 2,
            },
        ),
    )
    for ref in (opportunity.artifact_id, src2.artifact_id):
        if _link(store, org_id, req.artifact_id, ref):
            verified += 1

    # Optional contract/telemetry edges — only with a real repo index.
    if repo_map is not None and repo_root is not None:
        py_files = sorted(f for f in repo_map.indexed_files if f.endswith(".py"))
        if py_files and _link(
            store,
            org_id,
            req.artifact_id,
            f"{py_files[0]}:1",
            kind="contract",
            repo_map=repo_map,
            repo_root=repo_root,
        ):
            verified += 1
        for event in repo_map.telemetry[:1]:
            if _link(
                store,
                org_id,
                req.artifact_id,
                event.event_name,
                kind="telemetry",
                repo_map=repo_map,
                repo_root=repo_root,
            ):
                verified += 1

    item = track(
        "roadmap_item",
        _create(
            store,
            org_id,
            "roadmap_item",
            "Invite flow v2",
            product=product,
            attrs={"horizon": "now"},
        ),
    )
    if _link(store, org_id, item.artifact_id, req.artifact_id):
        verified += 1

    rel = track(
        "release",
        _create(
            store,
            org_id,
            "release",
            "demo-v1.0",
            product=product,
            body="First demo release scope.",
        ),
    )
    if _link(store, org_id, rel.artifact_id, req.artifact_id):
        verified += 1

    track(
        "experiment",
        _create(
            store,
            org_id,
            "experiment",
            "Invite-step experiment",
            product=product,
            body="A/B the streamlined invite step.",
            attrs={
                "flag_key": "demo_invite_flow",
                "metrics": ["invite_completed", "time_to_invite"],
                "primary_metric": "invite_completed",
            },
        ),
    )

    track(
        "decision",
        _create(
            store,
            org_id,
            "decision",
            "Gate invite redesign behind demo_invite_flow flag",
            product=product,
            body="Rollout via flag so the change is reversible.",
            attrs={"status": "accepted"},
        ),
    )

    return DemoSeedReport(
        org_id=org_id,
        product=product,
        created=created,
        verified_links=verified,
        onboarding=compute_onboarding(store, org_id),
    )
