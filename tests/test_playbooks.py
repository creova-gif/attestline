"""Tests for execution playbooks + verified-usage stats (moat phase 7)."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from api.server import create_app
from attestline.audit_log import AuditEvent, FileAuditStore
from attestline.playbooks import (
    PLAYBOOKS,
    build_playbook_report,
    playbook_stats,
)


def _ev(
    workflow: str,
    *,
    ts: str,
    verdict: str = "READY",
    failed_steps: int | None = 0,
    failed_ids: str = "",
) -> AuditEvent:
    fields: dict[str, str] = {"workflow": workflow, "verdict": verdict, "steps": "4"}
    if failed_steps is not None:
        fields["failed_steps"] = str(failed_steps)
        fields["failed_step_ids"] = failed_ids
    return AuditEvent(event="agent_workflow_run", timestamp=ts, org_id="o", fields=fields)


def test_catalog_covers_both_workflows() -> None:
    names = {p.name for p in PLAYBOOKS}
    assert names == {"release-check", "spec-review"}
    for pb in PLAYBOOKS:
        assert pb.steps, pb.name
        assert pb.description


def test_stats_count_verified_and_unverified() -> None:
    events = [
        _ev("release-check", ts="2024-01-01T00:00:00Z"),
        _ev("release-check", ts="2024-01-02T00:00:00Z", failed_steps=1, failed_ids="edge-cases"),
        _ev("release-check", ts="2024-01-03T00:00:00Z"),  # legacy: no fields
        _ev("spec-review", ts="2024-01-02T00:00:00Z"),
        AuditEvent(event="audit_log_read", timestamp="2024-01-03T00:00:00Z", fields={}),
    ]
    # Remove outcome fields from the third event to simulate legacy.
    legacy = events[2]
    events[2] = AuditEvent(
        event=legacy.event,
        timestamp=legacy.timestamp,
        org_id=legacy.org_id,
        fields={"workflow": "release-check", "verdict": "READY"},
    )
    stats = {s.name: s for s in playbook_stats(events)}
    rc = stats["release-check"]
    assert rc.runs == 3
    assert rc.verified_runs == 1
    assert rc.failed_runs == 1
    assert rc.unverified_runs == 1
    assert rc.last_run == "2024-01-03T00:00:00Z"
    assert rc.last_verdict == "READY"
    assert stats["spec-review"].runs == 1


def test_flaky_step_generates_adjustment() -> None:
    events = [
        _ev("spec-review", ts=f"2024-01-0{i}T00:00:00Z", failed_steps=1, failed_ids="fix-prd")
        for i in range(1, 5)
    ] + [
        _ev("spec-review", ts="2024-01-05T00:00:00Z"),
    ]
    stats = {s.name: s for s in playbook_stats(events)}
    sr = stats["spec-review"]
    assert sr.step_failures[0].step_id == "fix-prd"
    assert sr.step_failures[0].failures == 4
    assert any("fix-prd" in a or "repairable" in a for a in sr.adjustments)


def test_report_merges_catalog_and_stats() -> None:
    report = build_playbook_report([], configured=False)
    assert report.configured is False
    assert len(report.playbooks) == 2
    stats = report.playbooks[0]["stats"]
    assert isinstance(stats, dict)
    assert stats["runs"] == 0


def test_playbooks_endpoint(tmp_path: Path) -> None:
    store = FileAuditStore(tmp_path / "audit.jsonl")
    store.append(
        "agent_workflow_run",
        {
            "workflow": "release-check",
            "steps": "4",
            "failed_steps": "0",
            "failed_step_ids": "",
            "verdict": "READY",
            "org_id": "o",
        },
    )
    app = create_app(api_token="secret-token", audit_store=store)
    client = TestClient(app)

    unauth = client.get("/v1/playbooks")
    assert unauth.status_code == 401

    resp = client.get("/v1/playbooks", headers={"Authorization": "Bearer secret-token"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["configured"] is True
    by_name = {p["name"]: p for p in body["playbooks"]}
    assert by_name["release-check"]["stats"]["runs"] >= 1
    assert by_name["release-check"]["stats"]["verified_runs"] >= 1
    assert by_name["spec-review"]["stats"]["runs"] == 0
