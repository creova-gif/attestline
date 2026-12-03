"""Evidence-backed delivery-risk prediction (execution-intelligence moat).

Deterministic, inspectable risk scoring grounded in the same evidence the
drift engine already produces — ``DriftReport`` findings, citation
fabrication counts, contract match ratio — plus trend context from
persisted audit-run history. Every point on the score names the finding or
metric that earned it; there is no model and no hidden weighting.

Calibration is honest about its limits: the same rule-based scorer is
replayed over consecutive audit-run pairs (features from run *i*, outcome =
did run *i+1* regress) to report an in-sample Brier score and the observed
base rate. It is a rule scorer evaluated on its own history — not a fitted
model — and the response says so.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from .models import DriftReport
from .run_history import AuditRunRecord

RiskLevel = Literal["low", "medium", "high", "critical"]
Trend = Literal["improving", "stable", "worsening", "unknown"]

# Regression definition shared by calibration and live trend: a follow-up
# run is a regression when the alignment score drops meaningfully, findings
# grow, fabricated citations appear, or the run becomes BLOCKED.
_SCORE_DROP = 5
_FINDINGS_GROWTH = 3


def _is_regression(prev: AuditRunRecord, nxt: AuditRunRecord) -> bool:
    return (
        nxt.score <= prev.score - _SCORE_DROP
        or nxt.findings_total >= prev.findings_total + _FINDINGS_GROWTH
        or (nxt.fabricated_citations > 0 and prev.fabricated_citations == 0)
        or (nxt.status == "BLOCKED" and prev.status != "BLOCKED")
    )


def _match_ratio(matched: int, total: int) -> float | None:
    if total <= 0:
        return None
    return matched / total


class RiskFactor(BaseModel):
    """One scored risk contribution with its evidence."""

    name: str
    points: int = Field(ge=0)
    detail: str


class CalibrationReport(BaseModel):
    """In-sample evaluation of the rule scorer on run history."""

    sample_size: int
    regressions: int
    base_rate: float
    brier_score: float | None
    note: str = (
        "Rule-based scorer replayed on consecutive audit runs for this org "
        "(in-sample). Not a fitted model — treat Brier as a sanity check, "
        "not a guarantee."
    )


class RiskPrediction(BaseModel):
    """Delivery-risk assessment for one repo/spec pair."""

    repo_root: str
    prd_path: str
    score: int = Field(ge=0, le=100)
    level: RiskLevel
    probability: float = Field(ge=0.0, le=1.0)
    factors: list[RiskFactor] = Field(default_factory=list)
    trend: Trend
    runs_used: int
    calibration: CalibrationReport
    engine: str = "deterministic-risk-v1"


def _level(score: int) -> RiskLevel:
    if score >= 75:
        return "critical"
    if score >= 50:
        return "high"
    if score >= 25:
        return "medium"
    return "low"


def _score_features(
    *,
    score: int,
    matched: int,
    total: int,
    citations_checked: int,
    fabricated: int,
    findings_total: int,
    findings_critical: int,
    findings_high: int,
    status_blocked: bool,
    trend_worsening: bool | None,
) -> list[RiskFactor]:
    """Shared rule set — same math for live reports and history replay."""
    factors: list[RiskFactor] = []

    critical_pts = min(findings_critical * 12, 36)
    if critical_pts:
        factors.append(
            RiskFactor(
                name="critical_findings",
                points=critical_pts,
                detail=f"{findings_critical} critical finding(s) "
                f"(12 pts each, cap 36)",
            )
        )
    high_pts = min(findings_high * 5, 20)
    if high_pts:
        factors.append(
            RiskFactor(
                name="high_findings",
                points=high_pts,
                detail=f"{findings_high} high-severity finding(s) "
                f"(5 pts each, cap 20)",
            )
        )
    other = max(findings_total - findings_critical - findings_high, 0)
    other_pts = min(other * 2, 10)
    if other_pts:
        factors.append(
            RiskFactor(
                name="other_findings",
                points=other_pts,
                detail=f"{other} medium/low finding(s) (2 pts each, cap 10)",
            )
        )
    if fabricated:
        fab_pts = min(fabricated * 15, 30)
        factors.append(
            RiskFactor(
                name="fabricated_citations",
                points=fab_pts,
                detail=f"{fabricated} fabricated citation(s) of "
                f"{citations_checked} checked (15 pts each, cap 30)",
            )
        )
    ratio = _match_ratio(matched, total)
    if ratio is not None:
        if ratio < 0.5:
            factors.append(
                RiskFactor(
                    name="low_match_ratio",
                    points=15,
                    detail=f"only {matched}/{total} spec contracts matched "
                    f"({ratio:.0%})",
                )
            )
        elif ratio < 0.75:
            factors.append(
                RiskFactor(
                    name="partial_match_ratio",
                    points=8,
                    detail=f"{matched}/{total} spec contracts matched "
                    f"({ratio:.0%})",
                )
            )
    if score < 50:
        factors.append(
            RiskFactor(
                name="low_alignment",
                points=10,
                detail=f"alignment score {score} < 50",
            )
        )
    elif score < 75:
        factors.append(
            RiskFactor(
                name="moderate_alignment",
                points=5,
                detail=f"alignment score {score} < 75",
            )
        )
    if status_blocked:
        factors.append(
            RiskFactor(
                name="blocked_status",
                points=10,
                detail="latest audit status is BLOCKED",
            )
        )
    if trend_worsening is True:
        factors.append(
            RiskFactor(
                name="worsening_trend",
                points=10,
                detail="drift is worsening vs the previous audit run",
            )
        )
    return factors


def _total(factors: list[RiskFactor]) -> int:
    return min(sum(f.points for f in factors), 100)


def _record_features(rec: AuditRunRecord, prev: AuditRunRecord | None) -> list[RiskFactor]:
    # History records don't split high vs medium/low severities — non-critical
    # findings are scored at the lower "other" rate (conservative).
    worsening = prev is not None and _is_regression(prev, rec)
    return _score_features(
        score=rec.score,
        matched=rec.matched_contracts,
        total=rec.total_spec_contracts,
        citations_checked=rec.citations_checked,
        fabricated=rec.fabricated_citations,
        findings_total=rec.findings_total,
        findings_critical=rec.findings_critical,
        findings_high=0,
        status_blocked=rec.status == "BLOCKED",
        trend_worsening=worsening if prev is not None else None,
    )


def calibrate(runs: list[AuditRunRecord]) -> CalibrationReport:
    """Replay the scorer over consecutive same-repo run pairs.

    Features come from run *i*; the label is whether run *i+1* regressed.
    Runs are grouped by repo_root and ordered by timestamp.
    """
    by_repo: dict[str, list[AuditRunRecord]] = {}
    for r in runs:
        by_repo.setdefault(r.repo_root, []).append(r)

    scored: list[tuple[float, int]] = []
    for repo_runs in by_repo.values():
        ordered = sorted(repo_runs, key=lambda r: r.timestamp)
        for i, rec in enumerate(ordered[:-1]):
            nxt = ordered[i + 1]
            factors = _record_features(rec, ordered[i - 1] if i > 0 else None)
            p = _total(factors) / 100.0
            y = 1 if _is_regression(rec, nxt) else 0
            scored.append((p, y))

    n = len(scored)
    if n == 0:
        return CalibrationReport(
            sample_size=0,
            regressions=0,
            base_rate=0.0,
            brier_score=None,
        )
    regressions = sum(y for _, y in scored)
    brier = sum((p - y) ** 2 for p, y in scored) / n
    return CalibrationReport(
        sample_size=n,
        regressions=regressions,
        base_rate=regressions / n,
        brier_score=round(brier, 4),
    )


def predict_risk(
    report: DriftReport,
    *,
    repo_root: str,
    prd_path: str,
    history: list[AuditRunRecord],
) -> RiskPrediction:
    """Score delivery risk for a freshly computed DriftReport."""
    repo_runs = sorted(
        (r for r in history if r.repo_root == repo_root),
        key=lambda r: r.timestamp,
    )
    prev = repo_runs[-1] if repo_runs else None

    findings_critical = sum(
        1 for f in report.findings if f.severity == "critical"
    )
    findings_high = sum(
        1 for f in report.findings if f.severity == "high"
    )

    worsening: bool | None = None
    trend: Trend = "unknown"
    if prev is not None:
        worsening = _is_regression(prev, _record_as_run(report, repo_root, prd_path))
        trend = "worsening" if worsening else (
            "improving"
            if prev.score - report.alignment_score.overall_score <= -_SCORE_DROP
            or prev.findings_total - len(report.findings) >= _FINDINGS_GROWTH
            else "stable"
        )

    factors = _score_features(
        score=report.alignment_score.overall_score,
        matched=report.matched_contracts,
        total=report.total_spec_contracts,
        citations_checked=report.total_citations_checked,
        fabricated=report.fabricated_citations_count,
        findings_total=len(report.findings),
        findings_critical=findings_critical,
        findings_high=findings_high,
        status_blocked=report.status == "BLOCKED",
        trend_worsening=worsening,
    )
    total = _total(factors)

    return RiskPrediction(
        repo_root=repo_root,
        prd_path=prd_path,
        score=total,
        level=_level(total),
        probability=round(total / 100.0, 4),
        factors=factors,
        trend=trend,
        runs_used=len(repo_runs),
        calibration=calibrate(history),
    )


def _record_as_run(
    report: DriftReport, repo_root: str, prd_path: str
) -> AuditRunRecord:
    """Shape a live report like a run record for trend comparison."""
    return AuditRunRecord(
        timestamp="",
        org_id="",
        repo_root=repo_root,
        prd_path=prd_path,
        verifier="engine",
        status=report.status,
        score=report.alignment_score.overall_score,
        matched_contracts=report.matched_contracts,
        total_spec_contracts=report.total_spec_contracts,
        citations_checked=report.total_citations_checked,
        fabricated_citations=report.fabricated_citations_count,
        findings_total=len(report.findings),
        findings_critical=sum(
            1 for f in report.findings if f.severity == "critical"
        ),
    )
