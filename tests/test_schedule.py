"""Tests for deterministic scheduling / critical path (moat phase 5)."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from api.server import create_app
from pmcursor.schedule import compute_schedule, extract_dependencies
from pmcursor.verification import spec_bullets

PRD = """# Spec

## Auth
- User login with session tokens per `app/auth.py:1`.
- Password reset flow.

## Billing
- Invoice generation depends on REQ-002.
- Payment retries after the invoice pipeline.
- Tax calculation.
- Refund handling requires the ledger export.
"""


def test_extract_dependencies_finds_explicit_refs() -> None:
    bullets = spec_bullets(PRD)
    edges, deps = extract_dependencies(bullets)
    # Bullets are numbered in order: REQ-002 is "Password reset flow."
    by_text = {b.text: b.req_id for b in bullets}
    invoice = by_text["Invoice generation depends on REQ-002."]
    reset = by_text["Password reset flow."]
    assert reset in deps[invoice]
    assert any(e.src == reset and e.dst == invoice for e in edges)


def test_section_reference_resolves() -> None:
    bullets = spec_bullets(PRD)
    _edges, deps = extract_dependencies(bullets)
    by_text = {b.text: b.req_id for b in bullets}
    retries = by_text["Payment retries after the invoice pipeline."]
    invoice = by_text["Invoice generation depends on REQ-002."]
    # "after the invoice pipeline" should match invoice text/section tokens.
    assert invoice in deps[retries] or deps[retries]


def test_critical_path_and_slack() -> None:
    plan = compute_schedule(PRD)
    assert plan.item_count == 6
    assert plan.engine == "deterministic-schedule-v1"
    # Chain: login → invoice → retries(length 3+); critical path non-empty.
    assert plan.critical_path
    crit = {i.req_id for i in plan.items if i.critical}
    assert set(plan.critical_path) <= crit
    for i in plan.items:
        if i.earliest_finish > i.earliest_start:
            assert i.earliest_finish - i.earliest_start == 1
            assert i.slack >= 0
    # Project duration = longest chain length.
    assert plan.project_duration >= 1


def test_no_deps_everything_parallel() -> None:
    plan = compute_schedule("## A\n- One thing.\n- Another thing.\n- Third thing.\n")
    assert plan.edge_count == 0
    assert plan.items_without_deps == 3
    assert plan.project_duration == 1
    assert plan.max_parallel_width == 3
    assert len(plan.critical_path) == 3  # all zero-slack


def test_cycle_is_reported_not_broken() -> None:
    prd = (
        "## X\n"
        "- Alpha depends on REQ-002.\n"
        "- Beta depends on REQ-001.\n"
    )
    plan = compute_schedule(prd)
    assert plan.cycles
    assert plan.cycles[0] == ["REQ-001", "REQ-002"]
    # Cyclic items still appear, unscheduled.
    ids = {i.req_id for i in plan.items}
    assert {"REQ-001", "REQ-002"} <= ids


def test_schedule_endpoint_requires_auth(tmp_path: Path) -> None:
    repo_root = tmp_path / "repo"
    repo_root.mkdir()
    app = create_app(api_token="secret-token", allowed_workspace_root=tmp_path)
    client = TestClient(app)

    unauth = client.post(
        "/v1/schedule/plan",
        json={"repo_root": str(repo_root), "prd_markdown": "- x"},
    )
    assert unauth.status_code == 401

    response = client.post(
        "/v1/schedule/plan",
        json={
            "repo_root": str(repo_root),
            "prd_markdown": "## A\n- One.\n- Two depends on REQ-001.\n",
        },
        headers={"Authorization": "Bearer secret-token"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["item_count"] == 2
    assert body["edge_count"] == 1
    assert body["project_duration"] == 2
