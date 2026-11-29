"""Tests for the persisted audit log store and the /v1/audit-log endpoint."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from api.server import create_app
from pmcursor.audit_log import FileAuditStore, parse_audit_line
from pmcursor.tenancy import OrgRegistry


def _store(tmp_path: Path) -> FileAuditStore:
    return FileAuditStore(tmp_path / "audit.jsonl")


def test_append_persists_and_promotes_org_id(tmp_path: Path) -> None:
    store = _store(tmp_path)
    record = store.append(
        "auth_failure", {"org_id": "acme", "presented": True, "request_id": "r1"}
    )
    assert record.event == "auth_failure"
    assert record.org_id == "acme"
    assert record.fields == {"presented": "True", "request_id": "r1"}
    assert record.timestamp.endswith("Z")

    reloaded = _store(tmp_path)
    assert reloaded.query() == [record]


def test_query_filters_and_orders_newest_first(tmp_path: Path) -> None:
    store = _store(tmp_path)
    store.append("auth_failure", {})
    store.append("admin_denied", {"org_id": "acme"})
    store.append("admin_denied", {"org_id": "beta"})
    store.append("auth_failure", {})

    all_events = store.query()
    assert [e.event for e in all_events] == [
        "auth_failure",
        "admin_denied",
        "admin_denied",
        "auth_failure",
    ]
    assert [e.org_id for e in store.query(event="admin_denied")] == [
        "beta",
        "acme",
    ]
    assert [e.org_id for e in store.query(org_id="acme")] == ["acme"]
    assert len(store.query(limit=2)) == 2


def test_query_since_filters_by_timestamp(tmp_path: Path) -> None:
    store = _store(tmp_path)
    for event, ts in (
        ("first", "2025-01-01T00:00:01Z"),
        ("second", "2025-01-01T00:00:02Z"),
        ("third", "2025-01-01T00:00:03Z"),
    ):
        store.store_path.parent.mkdir(parents=True, exist_ok=True)
        with store.store_path.open("a", encoding="utf-8") as handle:
            handle.write(
                f'{{"event":"{event}","timestamp":"{ts}",'
                f'"org_id":"","fields":{{}}}}\n'
            )
    cutoff = "2025-01-01T00:00:02Z"
    assert [e.event for e in store.query(since=cutoff)] == ["third", "second"]


def test_field_values_are_capped(tmp_path: Path) -> None:
    store = _store(tmp_path)
    record = store.append("big", {"blob": "x" * 10_000})
    assert len(record.fields["blob"]) == 500


def test_query_skips_malformed_lines(tmp_path: Path) -> None:
    store = _store(tmp_path)
    store.append("good", {})
    with store.store_path.open("a", encoding="utf-8") as handle:
        handle.write("{not json\n")
    store.append("good2", {})
    assert [e.event for e in store.query()] == ["good2", "good"]


def test_empty_store_returns_no_events(tmp_path: Path) -> None:
    assert _store(tmp_path).query() == []


def test_endpoint_reports_unconfigured(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("PMCURSOR_AUDIT_LOG", raising=False)
    client = TestClient(create_app(api_token="", audit_store=None))
    resp = client.get("/v1/audit-log")
    assert resp.status_code == 200
    assert resp.json() == {"configured": False, "events": []}


def test_endpoint_returns_events_for_admin(tmp_path: Path) -> None:
    store = _store(tmp_path)
    client = TestClient(
        create_app(api_token="admintoken", audit_store=store)
    )
    # Fire an auth-denied request so the store has a real event.
    denied = client.post(
        "/v1/index",
        json={"repo_root": "."},
        headers={"Authorization": "Bearer pmk_wrong"},
    )
    assert denied.status_code == 401

    resp = client.get(
        "/v1/audit-log", headers={"Authorization": "Bearer admintoken"}
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["configured"] is True
    assert any(e["event"] == "auth_failure" for e in body["events"])


def test_endpoint_scopes_org_keys_to_their_org(tmp_path: Path) -> None:
    store = _store(tmp_path)
    registry = OrgRegistry(tmp_path / "orgs.json")
    _, acme_key = registry.create_org("Acme", org_id="acme")
    store.append("admin_denied", {"org_id": "acme"})
    store.append("admin_denied", {"org_id": "beta"})

    client = TestClient(create_app(org_registry=registry, audit_store=store))
    resp = client.get(
        "/v1/audit-log", headers={"Authorization": f"Bearer {acme_key}"}
    )
    assert resp.status_code == 200
    orgs = {e["org_id"] for e in resp.json()["events"]}
    assert orgs == {"acme"}


def test_endpoint_filters_by_event_and_limit(tmp_path: Path) -> None:
    store = _store(tmp_path)
    store.append("auth_failure", {})
    store.append("admin_denied", {})
    store.append("auth_failure", {})

    client = TestClient(create_app(api_token="", audit_store=store))
    resp = client.get("/v1/audit-log", params={"event": "auth_failure", "limit": 1})
    assert resp.status_code == 200
    events = resp.json()["events"]
    assert len(events) == 1
    assert events[0]["event"] == "auth_failure"


def test_parse_audit_line_folds_spacey_values() -> None:
    assert parse_audit_line("not an audit line") is None
    assert parse_audit_line("event=") is None
    parsed = parse_audit_line(
        "event=org_roots_updated org_id=acme action=add root=/Users/my dir/repo"
    )
    assert parsed is not None
    event, fields = parsed
    assert event == "org_roots_updated"
    assert fields == {
        "org_id": "acme",
        "action": "add",
        "root": "/Users/my dir/repo",
    }


def test_registry_lifecycle_events_reach_store_via_handler(
    tmp_path: Path,
) -> None:
    store = _store(tmp_path)
    TestClient(create_app(audit_store=store))
    registry = OrgRegistry(tmp_path / "orgs.json")
    registry.create_org("Acme", org_id="acme")

    events = store.query(event="org_created")
    assert len(events) == 1
    assert events[0].org_id == "acme"


def test_request_id_cannot_forge_org_attribution(tmp_path: Path) -> None:
    """X-Request-ID containing 'org_id=beta' must not reattribute the event."""
    store = _store(tmp_path)
    registry = OrgRegistry(tmp_path / "orgs.json")
    _, acme_key = registry.create_org("Acme", org_id="acme")
    client = TestClient(create_app(org_registry=registry, audit_store=store))

    # Org key against an admin-only endpoint → admin_denied for acme, with a
    # hostile request id trying to move the event under org beta.
    resp = client.get(
        "/metrics",
        headers={
            "Authorization": f"Bearer {acme_key}",
            "X-Request-ID": "r org_id=beta",
        },
    )
    assert resp.status_code == 403

    denied = store.query(event="admin_denied")
    assert len(denied) == 1
    assert denied[0].org_id == "acme"
    assert store.query(org_id="beta") == []


def test_endpoint_rejects_invalid_since(tmp_path: Path) -> None:
    client = TestClient(create_app(api_token="", audit_store=_store(tmp_path)))
    resp = client.get("/v1/audit-log", params={"since": "not-a-timestamp"})
    assert resp.status_code == 400


def test_stores_are_scoped_per_app_instance(tmp_path: Path) -> None:
    store_a = FileAuditStore(tmp_path / "a.jsonl")
    store_b = FileAuditStore(tmp_path / "b.jsonl")
    client_a = TestClient(create_app(api_token="", audit_store=store_a))
    client_b = TestClient(create_app(api_token="", audit_store=store_b))

    store_a.append("only_in_a", {})
    assert [
        e["event"] for e in client_a.get("/v1/audit-log").json()["events"]
    ] == ["only_in_a"]
    # App B never sees store A's records — reads are per-app even though
    # event emission shares the process-global pmcursor.audit handler.
    b_events = client_b.get("/v1/audit-log").json()["events"]
    assert all(e["event"] != "only_in_a" for e in b_events)


def test_repo_root_text_cannot_forge_org_attribution(tmp_path: Path) -> None:
    """A repo_root containing ' org_id=beta' must not inject attribution."""
    store = _store(tmp_path)
    workspace = tmp_path / "ws"
    workspace.mkdir()
    client = TestClient(
        create_app(allowed_workspace_root=workspace, audit_store=store)
    )

    resp = client.post(
        "/v1/index", json={"repo_root": "/outside org_id=beta"}
    )
    assert resp.status_code == 403

    denied = store.query(event="repo_root_denied")
    assert len(denied) == 1
    # The event stays unattributed and the hostile substring is folded into
    # the repo_root field value rather than parsed as a field of its own.
    assert denied[0].org_id == ""
    assert denied[0].fields["repo_root"] == "/outside_org_id=beta"
    assert store.query(org_id="beta") == []


def test_parse_audit_line_first_field_wins() -> None:
    """A later key=value token must not overwrite an earlier field."""
    parsed = parse_audit_line(
        "event=org_roots_updated org_id=acme root=/tmp/x org_id=beta"
    )
    assert parsed is not None
    _, fields = parsed
    assert fields["org_id"] == "acme"


def test_rotation_keeps_prior_generation_queryable(tmp_path: Path) -> None:
    store = FileAuditStore(tmp_path / "audit.jsonl", max_bytes=600)
    for index in range(12):
        store.append("rot", {"i": index})

    assert store.rotated_path.exists()
    events = store.query()
    # Both generations are read: the newest events come from the live file and
    # the oldest survived rotation into .1 instead of being truncated away.
    assert events[0].fields["i"] == "11"
    indexes = {e.fields["i"] for e in events}
    assert len(indexes) >= 10


def test_rotation_caps_total_store_size(tmp_path: Path) -> None:
    store = FileAuditStore(tmp_path / "audit.jsonl", max_bytes=600)
    for index in range(20):
        store.append("rot", {"i": index})

    live = store.store_path.stat().st_size
    rotated = store.rotated_path.stat().st_size
    assert live <= 600
    assert live + rotated <= 1200


def test_audit_command_filters_and_json(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from pmcursor.cli import main

    path = tmp_path / "audit.jsonl"
    store = FileAuditStore(path)
    store.append("auth_failure", {"org_id": "acme", "request_id": "r1"})
    store.append("org_key_issued", {"org_id": "acme", "key_id": "k9"})
    store.append("auth_failure", {"org_id": "beta"})

    argv = ["audit", "--store", str(path)]
    assert main(argv) == 0
    plain = capsys.readouterr().out
    assert plain.count("\n") == 3
    assert "auth_failure" in plain and "org_key_issued" in plain

    assert main([*argv, "--org-id", "acme"]) == 0
    assert "beta" not in capsys.readouterr().out

    assert main([*argv, "--event", "org_key_issued"]) == 0
    assert capsys.readouterr().out.count("\n") == 1

    assert main([*argv, "--json"]) == 0
    events = json.loads(capsys.readouterr().out)["events"]
    assert len(events) == 3
    assert events[0]["event"] == "auth_failure"  # newest first

    assert main([*argv, "--since", "bad-timestamp"]) == 2
    assert "invalid" in capsys.readouterr().err


def test_audit_command_requires_store(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from pmcursor.cli import main

    monkeypatch.delenv("PMCURSOR_AUDIT_LOG", raising=False)
    monkeypatch.chdir(tmp_path)
    assert main(["audit"]) == 2
    assert "PMCURSOR_AUDIT_LOG" in capsys.readouterr().err


def test_audit_command_rejects_nonpositive_limit(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from pmcursor.cli import main

    path = tmp_path / "audit.jsonl"
    FileAuditStore(path).append("auth_failure", {})
    for bad in ("0", "-1"):
        assert main(["audit", "--store", str(path), "--limit", bad]) == 2
        assert "--limit" in capsys.readouterr().err
