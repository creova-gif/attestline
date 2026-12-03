"""Privacy-preserving delivery benchmarks (execution-intelligence moat).

Opt-in cohort aggregation over org-scoped audit-run history. An org
consents by writing a ``benchmark`` artifact (``benchmark-opt-in``); only
consented orgs contribute. Cohort aggregates are released only when at
least ``min_cohort`` orgs have opted in (k-anonymity floor), and every
released metric carries calibrated Laplace noise — the response states
the epsilon, sensitivity, and noise scale so the privacy budget is
inspectable, not implied.

Honesty constraints:

- No per-org rows are ever emitted — only cohort means.
- Orgs with zero audit runs contribute nothing (they are excluded from
  the metric denominator, which shrinks effective k — the floor check
  runs on *contributing* orgs, not just opted-in ones).
- The noise is real randomness (``random.SystemRandom``), seeded by the
  OS — not a fixed offset that could be averaged away across queries.
"""

from __future__ import annotations

import itertools
import math
import random
from datetime import UTC, datetime

from pydantic import BaseModel, Field

from .artifacts import Artifact, ArtifactKind, ArtifactStore
from .risk import is_regression
from .run_history import AuditRunRecord, RunHistoryStore
from .tenancy import OrgStore

OPT_IN_KIND: ArtifactKind = "benchmark"
OPT_IN_TITLE = "benchmark-opt-in"
OPT_IN_SCOPE = "org-benchmark-opt-in"

DEFAULT_MIN_COHORT = 3
DEFAULT_EPSILON = 1.0


class BenchmarkOptIn(BaseModel):
    """Response for the opt-in toggle."""

    org_id: str
    opted_in: bool
    artifact_id: str


def _opt_in_artifact(store: ArtifactStore, org_id: str) -> Artifact | None:
    for art in store.list_artifacts(org_id, kind=OPT_IN_KIND):
        if art.attrs.get("scope") == OPT_IN_SCOPE:
            return art
    return None


def set_benchmark_opt_in(
    store: ArtifactStore,
    org_id: str,
    *,
    opted_in: bool,
    actor: str = "",
) -> BenchmarkOptIn:
    """Upsert the org's benchmark opt-in artifact."""
    existing = _opt_in_artifact(store, org_id)
    attrs = {
        "scope": OPT_IN_SCOPE,
        "opted_in": opted_in,
        "updated_at": _utcnow(),
    }
    if existing is not None:
        art = store.update_artifact(org_id, existing.artifact_id, attrs=attrs)
        if art is None:
            raise RuntimeError("opt-in artifact vanished during update")
        return BenchmarkOptIn(
            org_id=org_id, opted_in=opted_in, artifact_id=art.artifact_id
        )
    art = store.create_artifact(
        org_id,
        OPT_IN_KIND,
        OPT_IN_TITLE,
        attrs=attrs,
        created_by=actor,
    )
    return BenchmarkOptIn(
        org_id=org_id, opted_in=opted_in, artifact_id=art.artifact_id
    )


def benchmark_opt_in(store: ArtifactStore, org_id: str) -> bool:
    art = _opt_in_artifact(store, org_id)
    return bool(art and art.attrs.get("opted_in") is True)


def opted_in_orgs(
    registry: OrgStore, artifact_store: ArtifactStore
) -> list[str]:
    """Org ids that have explicitly opted in."""
    out: list[str] = []
    for org in registry.list_orgs():
        if benchmark_opt_in(artifact_store, org.org_id):
            out.append(org.org_id)
    return sorted(out)


class OrgRunMetrics(BaseModel):
    """One org's contribution metrics (never emitted directly)."""

    org_id: str
    runs: int
    avg_score: float
    avg_findings: float
    regression_rate: float


def org_run_metrics(runs: list[AuditRunRecord]) -> OrgRunMetrics | None:
    """Aggregate one org's run history into benchmark metrics."""
    if not runs:
        return None
    by_repo: dict[str, list[AuditRunRecord]] = {}
    for r in runs:
        by_repo.setdefault(r.repo_root, []).append(r)
    regressions = 0
    transitions = 0
    for repo_runs in by_repo.values():
        ordered = sorted(repo_runs, key=lambda r: r.timestamp)
        for prev, nxt in itertools.pairwise(ordered):
            transitions += 1
            if is_regression(prev, nxt):
                regressions += 1
    return OrgRunMetrics(
        org_id=runs[0].org_id,
        runs=len(runs),
        avg_score=sum(r.score for r in runs) / len(runs),
        avg_findings=min(sum(r.findings_total for r in runs) / len(runs), 100.0),
        regression_rate=(regressions / transitions) if transitions else 0.0,
    )


def _utcnow() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def _laplace(rng: random.SystemRandom, scale: float) -> float:
    """One Laplace(0, scale) draw via inverse CDF."""
    u = rng.random() - 0.5
    return -scale * (1 if u < 0 else -1) * math.log(1 - 2 * abs(u))


class NoisyMetric(BaseModel):
    """A cohort mean with its DP noise parameters exposed."""

    value: float
    sensitivity: float
    noise_scale: float
    contributing_orgs: int


class BenchmarkReport(BaseModel):
    """Cohort benchmark response — aggregates only, k-gated, DP-noised."""

    configured: bool
    opted_in_orgs: int
    contributing_orgs: int
    min_cohort: int
    released: bool
    reason: str = ""
    caller_opted_in: bool | None = None
    epsilon: float
    mechanism: str = "laplace"
    metrics: dict[str, NoisyMetric] = Field(default_factory=dict)
    note: str = (
        "Aggregates only — no per-org rows are ever emitted. Values carry "
        "Laplace noise calibrated to the stated epsilon; treat small "
        "differences as noise."
    )


def _noisy_mean(
    values: list[float],
    *,
    value_range: float,
    epsilon: float,
    rng: random.SystemRandom,
    lo: float = 0.0,
) -> NoisyMetric:
    """Mean of per-org values with Laplace noise, clamped to [lo, hi].

    Sensitivity of the mean to one org's contribution is
    ``value_range / cohort_size``. Clamping is valid post-processing —
    it cannot weaken the DP guarantee and keeps reported values inside
    the metric's meaningful range.
    """
    k = len(values)
    sensitivity = value_range / k
    scale = sensitivity / epsilon
    mean = sum(values) / k
    noisy = mean + _laplace(rng, scale)
    return NoisyMetric(
        value=round(min(max(noisy, lo), value_range), 4),
        sensitivity=round(sensitivity, 6),
        noise_scale=round(scale, 6),
        contributing_orgs=k,
    )


def benchmark_report(
    registry: OrgStore,
    artifact_store: ArtifactStore,
    run_history_store: RunHistoryStore,
    *,
    min_cohort: int = DEFAULT_MIN_COHORT,
    epsilon: float = DEFAULT_EPSILON,
    rng: random.SystemRandom | None = None,
) -> BenchmarkReport:
    """Build the cohort benchmark report.

    """
    opted = opted_in_orgs(registry, artifact_store)
    rng = rng or random.SystemRandom()

    if len(opted) < min_cohort:
        return BenchmarkReport(
            configured=True,
            opted_in_orgs=len(opted),
            contributing_orgs=0,
            min_cohort=min_cohort,
            released=False,
            reason=(
                f"k-anonymity floor not met: {len(opted)} org(s) opted in, "
                f"need {min_cohort}. No aggregates are emitted below the "
                f"floor — opted-in orgs are counted, never identified."
            ),
            epsilon=epsilon,
        )

    per_org: list[OrgRunMetrics] = []
    for org_id in opted:
        runs = run_history_store.query(org_id=org_id, limit=500)
        metrics = org_run_metrics(list(runs))
        if metrics is not None:
            per_org.append(metrics)

    if len(per_org) < min_cohort:
        return BenchmarkReport(
            configured=True,
            opted_in_orgs=len(opted),
            contributing_orgs=len(per_org),
            min_cohort=min_cohort,
            released=False,
            reason=(
                f"Only {len(per_org)} opted-in org(s) have audit-run "
                f"history — need {min_cohort} contributing orgs before "
                f"aggregates are released."
            ),
            epsilon=epsilon,
        )

    cohort_metrics = {
        "avg_alignment_score": _noisy_mean(
            [m.avg_score for m in per_org],
            value_range=100.0,
            epsilon=epsilon,
            rng=rng,
        ),
        "avg_findings_per_run": _noisy_mean(
            [min(m.avg_findings, 100.0) for m in per_org],
            value_range=100.0,  # findings are unbounded; clip below
            epsilon=epsilon,
            rng=rng,
        ),
        "regression_rate": _noisy_mean(
            [min(m.regression_rate, 1.0) for m in per_org],
            value_range=1.0,
            epsilon=epsilon,
            rng=rng,
        ),
    }
    return BenchmarkReport(
        configured=True,
        opted_in_orgs=len(opted),
        contributing_orgs=len(per_org),
        min_cohort=min_cohort,
        released=True,
        epsilon=epsilon,
        metrics=cohort_metrics,
    )
