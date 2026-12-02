"""Tests for the persisted audit-run history store and /v1/audit-runs."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from api.server import create_app
from pmcursor.models import DriftFinding, DriftReport, SpecAlignmentScore
from pmcursor.run_history import (
    AuditRunRecord,
    FileRunHistoryStore,
    record_from_drift_report,
)
from pmcursor.tenancy import OrgRegistry


def _store(tmp_path: Path) -> FileRunHistoryStore:
    return FileRunHistoryStore(tmp_path / "runs.jsonl")


def _record(org_id: str = "", score: int = 80) -> AuditRunRecord:
    return AuditRunRecord(
        timestamp="2026-01-01T00:00:00Z",
        org_id=org_id,
        repo_root="/repo",
        prd_path="PRD.md",
        status="DONE",
        score=score,
        findings_total=2,
        findings_critical=1,
    )


def test_append_persists_and_query_returns_newest_first(tmp_path: Path) -> None:
    store = _store(tmp_path)
    store.append(_record(score=70))
    store.append(_record(score=80))

    reloaded = _store(tmp_path)
    runs = reloaded.query()
    assert [r.score for r in runs] == [80, 70]


def test_query_scopes_to_org(tmp_path: Path) -> None:
    store = _store(tmp_path)
    store.append(_record(org_id="acme"))
    store.append(_record(org_id="beta"))
    store.append(_record(org_id="acme"))

    assert [r.org_id for r in store.query(org_id="acme")] == ["acme", "acme"]
    assert len(store.query()) == 3


def test_record_from_drift_report_maps_fields() -> None:
    report = DriftReport(
        prd_path="PRD.md",
        status="DONE_WITH_CONCERNS",
        alignment_score=SpecAlignmentScore(
            overall_score=76,
            deterministic_score=80,
            workflow_score=70,
            has_acceptance_cards=True,
            has_rollback_section=False,
            has_out_of_scope_section=False,
            has_adr_references=False,
        ),
        total_spec_contracts=10,
        matched_contracts=8,
        total_citations_checked=20,
        fabricated_citations_count=1,
        findings=[
            DriftFinding(
                category="type_mismatch",
                severity="critical",
                spec_reference="REQ-1",
                message="mismatch",
                remediation="fix",
            ),
            DriftFinding(
                category="missing_model",
                severity="low",
                spec_reference="REQ-2",
                message="missing",
                remediation="add",
            ),
        ],
    )
    record = record_from_drift_report(
        report, org_id="acme", repo_root="/repo", prd_path="PRD.md"
    )
    assert record.score == 76
    assert record.status == "DONE_WITH_CONCERNS"
    assert record.findings_total == 2
    assert record.findings_critical == 1
    assert record.citations_checked == 20
    assert record.fabricated_citations == 1
    assert record.verifier == "engine"


def test_endpoint_unconfigured(tmp_path: Path) -> None:
    client = TestClient(create_app(api_token="", run_history_store=None))
    resp = client.get("/v1/audit-runs")
    assert resp.status_code == 200
    assert resp.json() == {"configured": False, "runs": []}


def test_endpoint_returns_runs_newest_first(tmp_path: Path) -> None:
    store = _store(tmp_path)
    store.append(_record(score=70))
    store.append(_record(score=90))
    client = TestClient(create_app(api_token="admintoken", run_history_store=store))
    resp = client.get(
        "/v1/audit-runs", headers={"Authorization": "Bearer admintoken"}
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["configured"] is True
    assert [r["score"] for r in body["runs"]] == [90, 70]


def test_endpoint_scopes_org_keys(tmp_path: Path) -> None:
    store = _store(tmp_path)
    registry = OrgRegistry(tmp_path / "orgs.json")
    _, acme_key = registry.create_org("Acme", org_id="acme")
    store.append(_record(org_id="acme"))
    store.append(_record(org_id="beta"))

    client = TestClient(
        create_app(org_registry=registry, run_history_store=store)
    )
    resp = client.get(
        "/v1/audit-runs", headers={"Authorization": f"Bearer {acme_key}"}
    )
    assert resp.status_code == 200
    assert {r["org_id"] for r in resp.json()["runs"]} == {"acme"}


def _create_sample_repo(base: Path) -> Path:
    repo = base / "sample_repo"
    repo.mkdir()
    (repo / "models.py").write_text(
        "from pydantic import BaseModel\n\nclass User(BaseModel):\n    id: int\n",
        encoding="utf-8",
    )
    return repo


def test_drift_audit_records_run(tmp_path: Path) -> None:
    repo = _create_sample_repo(tmp_path)
    store = _store(tmp_path)
    client = TestClient(create_app(api_token="", run_history_store=store))

    payload: dict[str, Any] = {
        "repo_root": str(repo),
        "prd_markdown": "# PRD\n\n- User model\n",
        "prd_path": "PRD.md",
    }
    resp = client.post("/v1/drift/audit", json=payload)
    assert resp.status_code == 200

    runs = store.query()
    assert len(runs) == 1
    assert runs[0].verifier == "engine"
    assert runs[0].findings_total >= 0


def test_drift_audit_survives_history_failure(
    tmp_path: Path, monkeypatch: Any
) -> None:
    repo = _create_sample_repo(tmp_path)

    class FailingStore:
        def append(self, record: AuditRunRecord) -> AuditRunRecord:
            raise OSError("disk full")

        def query(self, **kwargs: Any) -> list[AuditRunRecord]:
            return []

    client = TestClient(create_app(api_token="", run_history_store=FailingStore()))
    payload: dict[str, Any] = {
        "repo_root": str(repo),
        "prd_markdown": "# PRD\n\n- User model\n",
        "prd_path": "PRD.md",
    }
    resp = client.post("/v1/drift/audit", json=payload)
    assert resp.status_code == 200
