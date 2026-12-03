"""Execution playbooks — named agent workflows with verified-usage stats.

A playbook is a fixed pipeline of deterministic steps (the workflows in
``workflows.py``). Every ``POST /v1/agent/run`` already audit-logs an
``agent_workflow_run`` event; this module turns that event stream into
per-playbook outcome stats — runs, verified runs (zero failed steps),
per-step failure counts — and deterministic improvement suggestions.

Honesty constraints:

- Stats come only from persisted audit events. Events written before
  ``failed_steps``/``failed_step_ids`` were emitted are counted as
  *unverified* — their outcome is unknown, not assumed good.
- "Learned adjustments" are suggestions computed from verified outcomes,
  never silent mutations: playbook steps are code, and the report says so.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .audit_log import AuditEvent

PlaybookName = Literal["release-check", "spec-review"]


class PlaybookStepDef(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    label: str


class PlaybookDef(BaseModel):
    """Static description of one executable playbook."""

    model_config = ConfigDict(frozen=True)

    name: PlaybookName
    label: str
    description: str
    steps: list[PlaybookStepDef]


PLAYBOOKS: tuple[PlaybookDef, ...] = (
    PlaybookDef(
        name="release-check",
        label="Release check",
        description=(
            "Ship-readiness pipeline: drift audit → edge-case checklist → "
            "scope coverage → PM verdict."
        ),
        steps=[
            PlaybookStepDef(id="drift-audit", label="Run drift audit"),
            PlaybookStepDef(id="edge-cases", label="Generate edge-case checklist"),
            PlaybookStepDef(id="scope-coverage", label="Compute scope coverage"),
            PlaybookStepDef(id="pm-summary", label="Write PM verdict"),
        ],
    ),
    PlaybookDef(
        name="spec-review",
        label="Spec review",
        description=(
            "Spec-health pipeline: drift audit → repairable citation/type "
            "scan → PM verdict."
        ),
        steps=[
            PlaybookStepDef(id="drift-audit", label="Run drift audit"),
            PlaybookStepDef(id="fix-prd", label="Find repairable citations and types"),
            PlaybookStepDef(id="pm-summary", label="Write PM verdict"),
        ],
    ),
)


class StepFailureStat(BaseModel):
    step_id: str
    failures: int
    runs_observed: int


class PlaybookStats(BaseModel):
    """Verified-usage outcome stats for one playbook."""

    name: str
    runs: int = 0
    verified_runs: int = 0  # failed_steps field present and == 0
    unverified_runs: int = 0  # legacy events without outcome fields
    failed_runs: int = 0  # failed_steps > 0
    last_verdict: str = ""
    last_run: str = ""
    step_failures: list[StepFailureStat] = Field(default_factory=list)
    adjustments: list[str] = Field(default_factory=list)


# A step failing in more than this share of *verified* runs earns a
# deterministic adjustment suggestion.
_FLAKY_STEP_THRESHOLD = 0.25
_MIN_RUNS_FOR_ADJUSTMENT = 3


def _int_field(event: AuditEvent, key: str) -> int | None:
    raw = event.fields.get(key)
    if raw is None:
        return None
    try:
        return int(raw)
    except ValueError:
        return None


def playbook_stats(events: list[AuditEvent]) -> list[PlaybookStats]:
    """Aggregate ``agent_workflow_run`` audit events per playbook.

    ``events`` may contain any mix; non-matching events are ignored.
    """
    stats: dict[str, PlaybookStats] = {
        pb.name: PlaybookStats(name=pb.name) for pb in PLAYBOOKS
    }
    step_fail_counts: dict[str, dict[str, int]] = {
        pb.name: {} for pb in PLAYBOOKS
    }
    verified_counts: dict[str, int] = {pb.name: 0 for pb in PLAYBOOKS}

    for ev in events:
        if ev.event != "agent_workflow_run":
            continue
        name = ev.fields.get("workflow", "")
        st = stats.get(name)
        if st is None:
            continue
        st.runs += 1
        if ev.timestamp and (not st.last_run or ev.timestamp > st.last_run):
            st.last_run = ev.timestamp
            st.last_verdict = ev.fields.get("verdict", "")

        failed_steps = _int_field(ev, "failed_steps")
        if failed_steps is None:
            st.unverified_runs += 1
            continue
        verified_counts[name] += 1
        if failed_steps == 0:
            st.verified_runs += 1
        else:
            st.failed_runs += 1
            for sid in ev.fields.get("failed_step_ids", "").split(","):
                sid = sid.strip()
                if sid:
                    step_fail_counts[name][sid] = (
                        step_fail_counts[name].get(sid, 0) + 1
                    )

    for pb in PLAYBOOKS:
        st = stats[pb.name]
        observed = verified_counts[pb.name]
        known_labels = {s.id: s.label for s in pb.steps}
        for sid, count in sorted(
            step_fail_counts[pb.name].items(), key=lambda kv: -kv[1]
        ):
            share = count / observed if observed else 0.0
            st.step_failures.append(
                StepFailureStat(
                    step_id=sid,
                    failures=count,
                    runs_observed=observed,
                )
            )
            label = known_labels.get(sid, sid)
            if (
                observed >= _MIN_RUNS_FOR_ADJUSTMENT
                and share >= _FLAKY_STEP_THRESHOLD
            ):
                st.adjustments.append(
                    f"Step '{label}' failed in {count}/{observed} verified "
                    f"runs ({share:.0%}) — treat its output as unreliable "
                    f"until the underlying check is fixed."
                )
        if st.unverified_runs and not st.verified_runs:
            st.adjustments.append(
                f"All {st.unverified_runs} recorded run(s) predate outcome "
                f"tracking — re-run to establish a verified baseline."
            )
    return [stats[pb.name] for pb in PLAYBOOKS]


class PlaybookReport(BaseModel):
    """Full playbook catalog + verified-usage stats for an org."""

    configured: bool
    playbooks: list[dict[str, object]] = Field(default_factory=list)
    events_scanned: int = 0
    note: str = (
        "Stats derive only from persisted agent_workflow_run audit events. "
        "Adjustments are deterministic suggestions — playbook steps are "
        "code, not learned parameters."
    )


def build_playbook_report(
    events: list[AuditEvent], *, configured: bool
) -> PlaybookReport:
    """Merge the static catalog with computed stats."""
    stats_by_name = {s.name: s for s in playbook_stats(events)}
    playbooks: list[dict[str, object]] = []
    for pb in PLAYBOOKS:
        st = stats_by_name[pb.name]
        playbooks.append(
            {
                "name": pb.name,
                "label": pb.label,
                "description": pb.description,
                "steps": [s.model_dump() for s in pb.steps],
                "stats": st.model_dump(),
            }
        )
    return PlaybookReport(
        configured=configured,
        playbooks=playbooks,
        events_scanned=len(events),
    )
