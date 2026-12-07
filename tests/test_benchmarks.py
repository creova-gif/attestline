"""Tests for privacy-preserving benchmarks (moat phase 8)."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from api.server import create_app
from attestline.artifacts import FileArtifactStore
from attestline.benchmarks import (
    benchmark_opt_in,
    benchmark_report,
    opted_in_orgs,
    org_run_metrics,
    set_benchmark_opt_in,
)
from attestline.run_history import AuditRunRecord
from attestline.tenancy import OrgRegistry

ADMIN = {"Authorization": "Bearer admintoken"}


def _registry(tmp_path: Path, org_ids: list[str]) -> OrgRegistry:
    reg = OrgRegistry(tmp_path / "orgs.json")
    for oid in org_ids:
        reg.create_org(oid, org_id=oid)
    return reg


def _runs(org_id: str, scores: list[int]) -> list[AuditRunRecord]:
    return [
        AuditRunRecord(
            timestamp=f"2024-01-{i + 1:02d}T00:00:00Z",
            org_id=org_id,
            repo_root="/repo",
            prd_path="PRD.md",
            verifier="engine",
            status="DONE_WITH_CONCERNS",
            score=s,
            matched_contracts=8,
            total_spec_contracts=10,
            citations_checked=20,
            fabricated_citations=0,
            findings_total=2,
            findings_critical=0,
        )
        for i, s in enumerate(scores)
    ]


def test_opt_in_upsert_and_read(tmp_path: Path) -> None:
    store = FileArtifactStore(tmp_path / "a.json")
    r1 = set_benchmark_opt_in(store, "acme", opted_in=True)
    assert benchmark_opt_in(store, "acme") is True
    r2 = set_benchmark_opt_in(store, "acme", opted_in=False)
    assert benchmark_opt_in(store, "acme") is False
    assert r1.artifact_id == r2.artifact_id  # upsert, not duplicate


def test_opted_in_orgs_only_counts_true(tmp_path: Path) -> None:
    reg = _registry(tmp_path, ["a", "b", "c"])
    store = FileArtifactStore(tmp_path / "a.json")
    set_benchmark_opt_in(store, "a", opted_in=True)
    set_benchmark_opt_in(store, "b", opted_in=False)
    assert opted_in_orgs(reg, store) == ["a"]


def test_org_run_metrics_basic() -> None:
    m = org_run_metrics(_runs("acme", [80, 90]))
    assert m is not None
    assert m.runs == 2
    assert m.avg_score == pytest.approx(85.0)
    assert org_run_metrics([]) is None


def test_report_below_floor_releases_nothing(tmp_path: Path) -> None:
    reg = _registry(tmp_path, ["a", "b"])
    store = FileArtifactStore(tmp_path / "a.json")
    for oid in ("a", "b"):
        set_benchmark_opt_in(store, oid, opted_in=True)

    # No run history store contents → contributing = 0.
    class EmptyRuns:
        def query(self, **kwargs: object) -> list[AuditRunRecord]:
            return []

    rep = benchmark_report(reg, store, EmptyRuns(), min_cohort=2)  # type: ignore[arg-type]
    assert rep.released is False
    assert rep.opted_in_orgs == 2
    assert rep.metrics == {}
    assert "floor" in rep.reason or "contributing" in rep.reason


def test_report_releases_noised_aggregates(tmp_path: Path) -> None:
    reg = _registry(tmp_path, ["a", "b", "c"])
    store = FileArtifactStore(tmp_path / "a.json")
    for oid in ("a", "b", "c"):
        set_benchmark_opt_in(store, oid, opted_in=True)

    class Runs:
        def query(self, *, org_id: str | None = None, limit: int = 100) -> list[AuditRunRecord]:
            assert org_id is not None
            return _runs(org_id, [80, 80, 80])

    rep = benchmark_report(reg, store, Runs(), min_cohort=3, epsilon=1.0)  # type: ignore[arg-type]
    assert rep.released is True
    assert rep.contributing_orgs == 3
    metric = rep.metrics["avg_alignment_score"]
    assert metric.contributing_orgs == 3
    # DP guarantees: value stays inside the metric's meaningful range and
    # the reported noise scale matches the analytic sensitivity.
    assert 0.0 <= metric.value <= 100.0
    assert metric.sensitivity == pytest.approx(100.0 / 3, abs=1e-3)
    assert metric.noise_scale == pytest.approx(metric.sensitivity, abs=1e-3)
    assert rep.epsilon == 1.0


def test_opt_in_endpoint_requires_admin(tmp_path: Path) -> None:
    reg = _registry(tmp_path, ["acme"])
    store = FileArtifactStore(tmp_path / "a.json")
    app = create_app(
        api_token="admintoken",
        org_registry=reg,
        artifact_store=store,
        run_history_store=None,
    )
    client = TestClient(app)

    unauth = client.put("/v1/benchmark/opt-in", json={"opted_in": True})
    assert unauth.status_code == 401

    # Member key cannot consent — needs org-admin.
    member_key = reg.issue_key("acme", label="member", role="member")
    member = client.put(
        "/v1/benchmark/opt-in",
        json={"opted_in": True},
        headers={"Authorization": f"Bearer {member_key}"},
    )
    assert member.status_code == 403

    # Deployment admin can opt in an explicit org.
    ok = client.put(
        "/v1/benchmark/opt-in",
        json={"opted_in": True, "org_id": "acme"},
        headers=ADMIN,
    )
    assert ok.status_code == 200
    assert ok.json()["opted_in"] is True
    assert benchmark_opt_in(store, "acme") is True


def test_benchmarks_endpoint_reports_floor(tmp_path: Path) -> None:
    reg = _registry(tmp_path, ["acme"])
    store = FileArtifactStore(tmp_path / "a.json")
    set_benchmark_opt_in(store, "acme", opted_in=True)

    class EmptyRuns:
        def query(self, **kwargs: object) -> list[AuditRunRecord]:
            return []

    app = create_app(
        api_token="admintoken",
        org_registry=reg,
        artifact_store=store,
        run_history_store=EmptyRuns(),  # type: ignore[arg-type]
    )
    client = TestClient(app)
    resp = client.get("/v1/benchmarks", headers=ADMIN)
    assert resp.status_code == 200
    body = resp.json()
    assert body["configured"] is True
    assert body["released"] is False
    assert body["opted_in_orgs"] == 1
