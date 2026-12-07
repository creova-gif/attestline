"""Tests for deterministic delivery-risk prediction (moat phase 4)."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from api.server import create_app
from attestline.models import (
    DriftFinding,
    DriftReport,
    SpecAlignmentScore,
)
from attestline.risk import calibrate, predict_risk
from attestline.run_history import AuditRunRecord


def _report(
    *,
    score: int = 80,
    matched: int = 8,
    total: int = 10,
    fabricated: int = 0,
    findings: list[DriftFinding] | None = None,
    status: str = "DONE_WITH_CONCERNS",
) -> DriftReport:
    return DriftReport(
        prd_path="PRD.md",
        status=status,  # type: ignore[arg-type]
        alignment_score=SpecAlignmentScore(
            overall_score=score,
            deterministic_score=score,
            workflow_score=score,
            has_acceptance_cards=True,
            has_rollback_section=True,
            has_out_of_scope_section=True,
            has_adr_references=True,
        ),
        total_spec_contracts=total,
        matched_contracts=matched,
        total_citations_checked=20,
        fabricated_citations_count=fabricated,
        findings=findings or [],
    )


def _run(
    timestamp: str,
    *,
    repo_root: str = "/repo",
    score: int = 80,
    findings_total: int = 2,
    findings_critical: int = 0,
    fabricated: int = 0,
    status: str = "DONE_WITH_CONCERNS",
) -> AuditRunRecord:
    return AuditRunRecord(
        timestamp=timestamp,
        org_id="org1",
        repo_root=repo_root,
        prd_path="PRD.md",
        verifier="engine",
        status=status,  # type: ignore[arg-type]
        score=score,
        matched_contracts=8,
        total_spec_contracts=10,
        citations_checked=20,
        fabricated_citations=fabricated,
        findings_total=findings_total,
        findings_critical=findings_critical,
    )


def test_clean_report_scores_low() -> None:
    pred = predict_risk(_report(), repo_root="/repo", prd_path="PRD.md", history=[])
    assert pred.score < 25
    assert pred.level == "low"
    assert pred.trend == "unknown"
    assert pred.factors == []
    assert pred.calibration.sample_size == 0


def test_critical_findings_and_fabrication_drive_high_score() -> None:
    findings = [
        DriftFinding(
            category="missing_model",
            severity="critical",
            spec_reference="Orders API",
            message="m",
            remediation="r",
        )
        for _ in range(3)
    ]
    pred = predict_risk(
        _report(score=40, matched=2, fabricated=2, findings=findings, status="BLOCKED"),
        repo_root="/repo",
        prd_path="PRD.md",
        history=[],
    )
    names = {f.name for f in pred.factors}
    assert "critical_findings" in names
    assert "fabricated_citations" in names
    assert "low_match_ratio" in names
    assert "low_alignment" in names
    assert "blocked_status" in names
    assert pred.score >= 75
    assert pred.level in ("high", "critical")


def test_worsening_trend_adds_points() -> None:
    history = [
        _run("2024-01-01T00:00:00Z", score=90, findings_total=1),
    ]
    pred = predict_risk(
        _report(
            score=60,
            matched=4,
            findings=[
                DriftFinding(
                    category="missing_route",
                    severity="high",
                    spec_reference="x",
                    message="m",
                    remediation="r",
                )
            ],
        ),
        repo_root="/repo",
        prd_path="PRD.md",
        history=history,
    )
    assert pred.trend == "worsening"
    assert any(f.name == "worsening_trend" for f in pred.factors)
    assert pred.runs_used == 1


def test_calibration_counts_regressions_and_brier() -> None:
    runs = [
        _run("2024-01-01T00:00:00Z", score=90, findings_total=0, status="DONE"),
        _run("2024-01-02T00:00:00Z", score=50, findings_total=8, status="BLOCKED"),
        _run("2024-01-03T00:00:00Z", score=85, findings_total=1, status="DONE"),
    ]
    cal = calibrate(runs)
    # Two consecutive pairs: run1→run2 regresses, run2→run3 improves.
    assert cal.sample_size == 2
    assert cal.regressions == 1
    assert cal.base_rate == 0.5
    assert cal.brier_score is not None
    assert 0.0 <= cal.brier_score <= 1.0


def test_calibration_ignores_other_repos() -> None:
    runs = [
        _run("2024-01-01T00:00:00Z", repo_root="/a", score=90),
        _run("2024-01-02T00:00:00Z", repo_root="/b", score=90),
    ]
    cal = calibrate(runs)
    assert cal.sample_size == 0  # no consecutive pairs within one repo


def test_risk_endpoint_requires_auth_and_scores(tmp_path: Path) -> None:
    repo_root = tmp_path / "repo"
    (repo_root / "app").mkdir(parents=True)
    (repo_root / "app" / "models.py").write_text("class Order:\n    pass\n", encoding="utf-8")
    app = create_app(api_token="secret-token", allowed_workspace_root=tmp_path)
    client = TestClient(app)
    headers = {"Authorization": "Bearer secret-token"}

    unauth = client.post(
        "/v1/risk/predict",
        json={"repo_root": str(repo_root), "prd_markdown": "- x"},
    )
    assert unauth.status_code == 401

    response = client.post(
        "/v1/risk/predict",
        json={
            "repo_root": str(repo_root),
            "prd_markdown": "## Scope\n- Order model per `app/models.py:1`.\n",
        },
        headers=headers,
    )
    assert response.status_code == 200
    body = response.json()
    assert body["engine"] == "deterministic-risk-v1"
    assert 0 <= body["score"] <= 100
    assert body["level"] in ("low", "medium", "high", "critical")
    assert "calibration" in body
    assert "factors" in body
