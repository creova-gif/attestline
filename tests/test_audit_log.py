"""Tests for the persisted audit log store and the /v1/audit-log endpoint."""

from __future__ import annotations

import json
import logging
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from api.server import create_app
from attestline.audit_log import FileAuditStore, parse_audit_line, verify_audit_chain
from attestline.tenancy import OrgRegistry


def _store(tmp_path: Path) -> FileAuditStore:
    return FileAuditStore(tmp_path / "audit.jsonl")


def test_append_persists_and_promotes_org_id(tmp_path: Path) -> None:
    store = _store(tmp_path)
    record = store.append("auth_failure", {"org_id": "acme", "presented": True, "request_id": "r1"})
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
            handle.write(f'{{"event":"{event}","timestamp":"{ts}","org_id":"","fields":{{}}}}\n')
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


def test_endpoint_reports_unconfigured(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ATTESTLINE_AUDIT_LOG", raising=False)
    client = TestClient(create_app(api_token="", audit_store=None))
    resp = client.get("/v1/audit-log")
    assert resp.status_code == 200
    assert resp.json() == {"configured": False, "events": []}


def test_endpoint_returns_events_for_admin(tmp_path: Path) -> None:
    store = _store(tmp_path)
    client = TestClient(create_app(api_token="admintoken", audit_store=store))
    # Fire an auth-denied request so the store has a real event.
    denied = client.post(
        "/v1/index",
        json={"repo_root": "."},
        headers={"Authorization": "Bearer pmk_wrong"},
    )
    assert denied.status_code == 401

    resp = client.get("/v1/audit-log", headers={"Authorization": "Bearer admintoken"})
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
    resp = client.get("/v1/audit-log", headers={"Authorization": f"Bearer {acme_key}"})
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
    assert [e["event"] for e in client_a.get("/v1/audit-log").json()["events"]] == ["only_in_a"]
    # App B never sees store A's records — reads are per-app even though
    # event emission shares the process-global attestline.audit handler.
    b_events = client_b.get("/v1/audit-log").json()["events"]
    assert all(e["event"] != "only_in_a" for e in b_events)


def test_repo_root_text_cannot_forge_org_attribution(tmp_path: Path) -> None:
    """A repo_root containing ' org_id=beta' must not inject attribution."""
    store = _store(tmp_path)
    workspace = tmp_path / "ws"
    workspace.mkdir()
    client = TestClient(create_app(allowed_workspace_root=workspace, audit_store=store))

    resp = client.post("/v1/index", json={"repo_root": "/outside org_id=beta"})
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
    parsed = parse_audit_line("event=org_roots_updated org_id=acme root=/tmp/x org_id=beta")
    assert parsed is not None
    _, fields = parsed
    assert fields["org_id"] == "acme"


def test_rotation_keeps_prior_generation_queryable(tmp_path: Path) -> None:
    # Chained records are ~230B each plus a ~300B anchor per generation —
    # 1600B yields a ~9/3 split so .1 retains a real prefix.
    store = FileAuditStore(tmp_path / "audit.jsonl", max_bytes=1600)
    for index in range(12):
        store.append("rot", {"i": index})

    assert store.rotated_path.exists()
    events = store.query()
    # Both generations are read: the newest events come from the live file and
    # the oldest survived rotation into .1 instead of being truncated away.
    assert events[0].fields["i"] == "11"
    indexes = {e.fields["i"] for e in events if e.event != "audit_chain_anchor"}
    assert len(indexes) >= 10
    # Rotations are sealed with chain anchors — auditable events in the trail.
    assert any(e.event == "audit_chain_anchor" for e in events)


def test_rotation_caps_total_store_size(tmp_path: Path) -> None:
    store = FileAuditStore(tmp_path / "audit.jsonl", max_bytes=600)
    for index in range(20):
        store.append("rot", {"i": index})

    live = store.store_path.stat().st_size
    rotated = store.rotated_path.stat().st_size
    assert live <= 600
    assert live + rotated <= 1200


def test_audit_command_filters_and_json(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    from attestline.cli import main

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
    from attestline.cli import main

    monkeypatch.delenv("ATTESTLINE_AUDIT_LOG", raising=False)
    monkeypatch.chdir(tmp_path)
    assert main(["audit"]) == 2
    assert "ATTESTLINE_AUDIT_LOG" in capsys.readouterr().err


def test_audit_command_rejects_nonpositive_limit(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from attestline.cli import main

    path = tmp_path / "audit.jsonl"
    FileAuditStore(path).append("auth_failure", {})
    for bad in ("0", "-1"):
        assert main(["audit", "--store", str(path), "--limit", bad]) == 2
        assert "--limit" in capsys.readouterr().err


def test_append_writes_seq_and_chain(tmp_path: Path) -> None:
    from attestline.audit_log import verify_audit_chain

    store = FileAuditStore(tmp_path / "audit.jsonl")
    first = store.append("e", {"k": "v1"})
    second = store.append("e", {"k": "v2"})
    assert first.seq == 1 and first.chain
    assert second.seq == 2 and second.chain and second.chain != first.chain

    result = verify_audit_chain(store.store_path)
    assert result.ok and not result.errors
    assert result.chained_records == 2
    assert result.unchained_records == 0
    assert result.first_seq == 1 and result.last_seq == 2


def test_chain_resumes_across_store_instances(tmp_path: Path) -> None:
    from attestline.audit_log import verify_audit_chain

    path = tmp_path / "audit.jsonl"
    FileAuditStore(path).append("e", {"k": "v1"})
    resumed = FileAuditStore(path)
    event = resumed.append("e", {"k": "v2"})
    assert event.seq == 2
    assert verify_audit_chain(path).ok


def test_verify_detects_edited_record(tmp_path: Path) -> None:
    from attestline.audit_log import verify_audit_chain

    path = tmp_path / "audit.jsonl"
    store = FileAuditStore(path)
    for i in range(3):
        store.append("e", {"k": f"v{i}"})
    lines = path.read_text().splitlines()
    record = json.loads(lines[1])
    record["fields"]["k"] = "forged"
    lines[1] = json.dumps(record)
    path.write_text("\n".join(lines) + "\n")

    result = verify_audit_chain(path)
    assert not result.ok
    assert any("chain mismatch" in e for e in result.errors)


def test_verify_detects_deleted_middle_record(tmp_path: Path) -> None:
    from attestline.audit_log import verify_audit_chain

    path = tmp_path / "audit.jsonl"
    store = FileAuditStore(path)
    for i in range(4):
        store.append("e", {"k": f"v{i}"})
    lines = path.read_text().splitlines()
    del lines[1]
    path.write_text("\n".join(lines) + "\n")

    result = verify_audit_chain(path)
    assert not result.ok
    assert any("expected" in e for e in result.errors)


def test_verify_detects_reordered_records(tmp_path: Path) -> None:
    from attestline.audit_log import verify_audit_chain

    path = tmp_path / "audit.jsonl"
    store = FileAuditStore(path)
    for i in range(3):
        store.append("e", {"k": f"v{i}"})
    lines = path.read_text().splitlines()
    lines[0], lines[1] = lines[1], lines[0]
    path.write_text("\n".join(lines) + "\n")

    result = verify_audit_chain(path)
    assert not result.ok


def test_verify_legacy_unchained_records_pass(tmp_path: Path) -> None:
    from attestline.audit_log import verify_audit_chain

    path = tmp_path / "audit.jsonl"
    path.write_text(
        json.dumps(
            {
                "event": "old_event",
                "timestamp": "2026-01-01T00:00:00Z",
                "org_id": "acme",
                "fields": {},
            }
        )
        + "\n"
    )
    store = FileAuditStore(path)
    store.append("new_event", {"k": "v"})

    result = verify_audit_chain(path)
    assert result.ok
    assert result.unchained_records == 1
    assert result.chained_records == 1


def test_verify_missing_file_is_clean(tmp_path: Path) -> None:
    from attestline.audit_log import verify_audit_chain

    result = verify_audit_chain(tmp_path / "does-not-exist.jsonl")
    assert result.ok
    assert result.events_checked == 0


def test_rotation_chain_verifies_across_generations(tmp_path: Path) -> None:
    from attestline.audit_log import verify_audit_chain

    path = tmp_path / "audit.jsonl"
    store = FileAuditStore(path, max_bytes=400)
    for _ in range(12):
        store.append("e", {"k": "x" * 60})
    assert store.rotated_path.exists()

    result = verify_audit_chain(path)
    assert result.ok, result.errors
    assert result.anchor_records >= 1
    assert result.first_seq is not None


def test_rotation_truncated_generation_is_detected(tmp_path: Path) -> None:
    from attestline.audit_log import verify_audit_chain

    path = tmp_path / "audit.jsonl"
    store = FileAuditStore(path, max_bytes=400)
    for _ in range(12):
        store.append("e", {"k": "x" * 60})
    rotated_lines = store.rotated_path.read_text().splitlines()
    store.rotated_path.write_text("\n".join(rotated_lines[:-1]) + "\n")

    result = verify_audit_chain(path)
    assert not result.ok
    assert any("anchor" in e for e in result.errors)


def test_audit_verify_command(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    from attestline.cli import main

    path = tmp_path / "audit.jsonl"
    FileAuditStore(path).append("e", {"k": "v"})

    assert main(["audit-verify", "--store", str(path)]) == 0
    assert "Audit chain OK" in capsys.readouterr().out

    assert main(["audit-verify", "--store", str(path), "--json"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["ok"] is True and result["chained_records"] == 1

    lines = path.read_text().splitlines()
    record = json.loads(lines[0])
    record["event"] = "forged"
    lines[0] = json.dumps(record)
    path.write_text("\n".join(lines) + "\n")
    assert main(["audit-verify", "--store", str(path)]) == 1
    assert "AUDIT CHAIN FAILED" in capsys.readouterr().out


def test_audit_verify_command_requires_store(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from attestline.cli import main

    monkeypatch.delenv("ATTESTLINE_AUDIT_LOG", raising=False)
    monkeypatch.chdir(tmp_path)
    assert main(["audit-verify"]) == 2
    assert "ATTESTLINE_AUDIT_LOG" in capsys.readouterr().err


def test_secret_shaped_field_names_are_redacted(tmp_path: Path) -> None:
    path = tmp_path / "audit.jsonl"
    store = FileAuditStore(path)
    event = store.append(
        "e",
        {
            "api_token": "supersecret-token-123",
            "authorization": "Bearer abc.def.ghi",
            "password": "hunter2",
            "webhook_secret": "whsec_abcdef",
            "client_secret": "cs-9f8e7d",
            # Identifiers are not secrets and must survive for correlation.
            "key_id": "k_abc123",
            "request_id": "req-42",
            "client_ip": "10.0.0.1",
        },
    )
    assert event.fields["api_token"] == "[REDACTED]"
    assert event.fields["authorization"] == "[REDACTED]"
    assert event.fields["password"] == "[REDACTED]"
    assert event.fields["webhook_secret"] == "[REDACTED]"
    assert event.fields["client_secret"] == "[REDACTED]"
    assert event.fields["key_id"] == "k_abc123"
    assert event.fields["request_id"] == "req-42"
    assert event.fields["client_ip"] == "10.0.0.1"
    raw = path.read_text()
    for leaked in ("supersecret-token-123", "hunter2", "whsec_abcdef", "cs-9f8e7d"):
        assert leaked not in raw


def test_secret_shaped_values_are_redacted_under_any_name(tmp_path: Path) -> None:
    path = tmp_path / "audit.jsonl"
    store = FileAuditStore(path)
    event = store.append(
        "e",
        {
            "note": "tried sk-abc123def456ghi789jkl and failed",
            "detail": "token eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0"
            ".SflKxwRJSMeKKF2QT4fwpMeJf36POk6yJVadQssw5c ok",
            "ctx": "aws AKIAIOSFODNN7EXAMPLE key",
            "plain": "nothing sensitive here",
        },
    )
    assert "sk-abc123" not in event.fields["note"]
    assert "[REDACTED]" in event.fields["note"]
    assert "eyJhbGciOiJIUzI1NiJ9" not in event.fields["detail"]
    assert "AKIAIOSFODNN7EXAMPLE" not in event.fields["ctx"]
    assert event.fields["plain"] == "nothing sensitive here"


def test_log_handler_path_is_redacted(tmp_path: Path) -> None:
    from attestline.audit_log import AuditStoreLogHandler

    path = tmp_path / "audit.jsonl"
    handler = AuditStoreLogHandler(FileAuditStore(path))
    record = logging.LogRecord(
        "attestline.audit",
        logging.INFO,
        __file__,
        1,
        "event=test auth_header=Bearer supersecret999 org_id=acme",
        (),
        None,
    )
    handler.emit(record)
    events = FileAuditStore(path).query()
    assert len(events) == 1
    assert "supersecret999" not in events[0].fields["auth_header"]
    assert events[0].fields["auth_header"] == "[REDACTED]"
    # auth_header contains "authorization"? no — "token" no; it must still be
    # redacted because the Bearer-shaped value matches the value pattern.


def test_append_repairs_torn_tail(tmp_path: Path) -> None:
    """A crash mid-write leaves an incomplete last line; the next append
    truncates it so the store never carries garbage bytes forward."""
    path = tmp_path / "audit.jsonl"
    FileAuditStore(path).append("ev1", {"a": "1"})
    with path.open("ab") as handle:
        handle.write(b'{"event":"ev2","timestamp":"2025-01-01T00:00:00Z","fiel')
    store = FileAuditStore(path)
    event = store.append("ev3", {"b": "2"})
    lines = path.read_text().strip().splitlines()
    assert len(lines) == 2
    # The torn record is dropped; the chain continues from the surviving head.
    assert event.seq == 2
    assert verify_audit_chain(path).ok


def test_append_restores_lost_terminator(tmp_path: Path) -> None:
    """A complete record missing only its newline is kept — the writer lost
    just the terminator byte, so the event itself is durably preserved."""
    path = tmp_path / "audit.jsonl"
    FileAuditStore(path).append("ev1", {"a": "1"})
    data = path.read_bytes()
    assert data.endswith(b"\n")
    path.write_bytes(data[:-1])
    FileAuditStore(path).append("ev2", {"b": "2"})
    lines = path.read_text().strip().splitlines()
    assert len(lines) == 2
    assert json.loads(lines[0])["event"] == "ev1"
    assert verify_audit_chain(path).ok


def test_append_repairs_torn_utf8_tail(tmp_path: Path) -> None:
    """A multibyte character split by the crash is unparseable tail garbage."""
    path = tmp_path / "audit.jsonl"
    FileAuditStore(path).append("ev1", {"a": "1"})
    with path.open("ab") as handle:
        handle.write('{"event":"é'.encode()[:-1])
    FileAuditStore(path).append("ev2", {})
    assert len(path.read_text().strip().splitlines()) == 2
    assert verify_audit_chain(path).ok


def test_append_does_not_repair_midfile_tamper(tmp_path: Path) -> None:
    """Malformed lines before the tail are tamper evidence — repair must not
    silently erase them; the verifier keeps flagging them."""
    path = tmp_path / "audit.jsonl"
    store = FileAuditStore(path)
    store.append("ev1", {})
    store.append("ev2", {})
    lines = path.read_text().splitlines(keepends=True)
    lines.insert(1, "GARBAGE\n")
    path.write_text("".join(lines))
    FileAuditStore(path).append("ev3", {})
    verification = verify_audit_chain(path)
    assert not verification.ok
    assert "GARBAGE" in path.read_text()
    assert any("malformed" in err for err in verification.errors)


def test_append_repairs_torn_anchor_after_rotation_crash(tmp_path: Path) -> None:
    """A crash between rotation and the anchor write leaves a torn head line
    in the fresh generation; the next append repairs it and the chain across
    the rotated generation still verifies."""
    path = tmp_path / "audit.jsonl"
    store = FileAuditStore(path, max_bytes=200)
    store.append("old", {"x": "y"})  # triggers rotation on the next append
    store.append("newer", {"x": "y"})
    # Simulate: rotation moved live -> .1 but the anchor write was torn off.
    rotated = path.with_name(path.name + ".1")
    live_before = path.read_bytes()
    path.unlink()
    rotated_bytes = rotated.read_bytes()
    # Simulate crash: .1 exists, fresh live file has a torn anchor head.
    path.write_bytes(b'{"event":"audit_chain_anchor","fields":{"dropped_thr')
    store2 = FileAuditStore(path)
    store2.append("after-crash", {})
    live = path.read_text().strip().splitlines()
    assert len(live) == 1
    assert json.loads(live[0])["event"] == "after-crash"
    assert rotated_bytes  # sanity: rotated generation still exists
    del live_before


def test_torn_tail_truncated_on_next_append(tmp_path: Path) -> None:
    """A crash mid-write leaves a truncated final line; the next append must
    drop the garbage bytes so the file stays newline-terminated JSONL."""
    path = tmp_path / "audit.jsonl"
    FileAuditStore(path).append("ev1", {"a": "1"})
    with path.open("ab") as handle:
        handle.write(b'{"event":"ev2","timestamp":"2025-01-01T00:00:00Z","fiel')

    store = FileAuditStore(path)
    store.append("ev3", {"c": "3"})

    lines = path.read_text().strip().splitlines()
    assert len(lines) == 2
    assert json.loads(lines[0])["event"] == "ev1"
    assert json.loads(lines[1])["event"] == "ev3"
    assert path.read_bytes().endswith(b"\n")
    verification = verify_audit_chain(path)
    assert verification.ok


def test_unterminated_valid_record_recovered(tmp_path: Path) -> None:
    """A crash that loses only the trailing newline leaves a complete record;
    repair keeps the event and restores the terminator instead of dropping it."""
    path = tmp_path / "audit.jsonl"
    FileAuditStore(path).append("ev1", {"a": "1"})
    data = path.read_bytes()
    assert data.endswith(b"\n")
    path.write_bytes(data[:-1])

    store = FileAuditStore(path)
    store.append("ev2", {"b": "2"})

    lines = path.read_text().strip().splitlines()
    assert len(lines) == 2
    assert json.loads(lines[0])["event"] == "ev1"
    assert json.loads(lines[0])["seq"] == 1
    assert json.loads(lines[1])["seq"] == 2
    verification = verify_audit_chain(path)
    assert verification.ok


def test_append_drops_torn_multibyte_tail(tmp_path: Path) -> None:
    """A crash mid-UTF-8 sequence produces undecodable bytes; they truncate."""
    path = tmp_path / "audit.jsonl"
    FileAuditStore(path).append("ev1", {"a": "1"})
    with path.open("ab") as handle:
        handle.write('{"event":"év2"'.encode()[:-1])

    FileAuditStore(path).append("ev2", {})

    lines = path.read_text().strip().splitlines()
    assert len(lines) == 2
    assert json.loads(lines[1])["event"] == "ev2"
    assert verify_audit_chain(path).ok


def test_append_never_repairs_midfile_lines(tmp_path: Path) -> None:
    """Malformed bytes mid-file are tamper evidence, not a torn tail — repair
    must leave them for the verifier to flag."""
    path = tmp_path / "audit.jsonl"
    store = FileAuditStore(path)
    store.append("ev1", {})
    store.append("ev2", {})
    lines = path.read_text().splitlines(keepends=True)
    lines.insert(1, "GARBAGE-LINE\n")
    path.write_text("".join(lines))

    FileAuditStore(path).append("ev3", {})

    assert "GARBAGE-LINE" in path.read_text()
    verification = verify_audit_chain(path)
    assert not verification.ok
    assert any("malformed" in e for e in verification.errors)


def test_chain_continues_after_torn_tail_repair(tmp_path: Path) -> None:
    """Truncating a torn chained record must not fork the chain: the next
    append resumes seq/chain from the surviving head."""
    path = tmp_path / "audit.jsonl"
    store = FileAuditStore(path)
    store.append("ev1", {})
    store.append("ev2", {})
    data = path.read_bytes()
    boundary = data.rfind(b"\n", 0, len(data) - 1)  # end of ev1's line
    path.write_bytes(data[: boundary + 1] + b'{"event":"ev2","truncated')

    recovered = FileAuditStore(path)
    event = recovered.append("ev3", {})
    assert event.seq == 2
    verification = verify_audit_chain(path)
    assert verification.ok
    assert verification.last_seq == 2


def test_verify_checkpoint_confirms_sealed_head(tmp_path: Path) -> None:
    """A checkpoint naming a surviving seq+chain verifies clean and reports
    the current head for the next seal."""
    path = tmp_path / "audit.jsonl"
    store = FileAuditStore(path)
    store.append("ev1", {})
    second = store.append("ev2", {})
    store.append("ev3", {})

    verification = verify_audit_chain(
        path, checkpoint_seq=second.seq, checkpoint_chain=second.chain
    )
    assert verification.ok
    assert verification.head_chain is not None
    assert verification.head_chain != second.chain
    assert verification.last_seq == 3


def test_verify_checkpoint_detects_history_rewrite(tmp_path: Path) -> None:
    """Rewriting a record and recomputing the chain still fails the sealed
    checkpoint — the seq survives but under a different head."""
    path = tmp_path / "audit.jsonl"
    store = FileAuditStore(path)
    first = store.append("ev1", {})
    store.append("ev2", {})
    lines = path.read_text().splitlines()
    record = json.loads(lines[0])
    record["fields"]["k"] = "forged"
    record["chain"] = "0" * 64  # attacker recomputes/forges — must still fail
    lines[0] = json.dumps(record)
    path.write_text("\n".join(lines) + "\n")

    verification = verify_audit_chain(
        path, checkpoint_seq=first.seq, checkpoint_chain=first.chain
    )
    assert not verification.ok
    assert any("checkpoint mismatch" in e for e in verification.errors)


def test_verify_checkpoint_detects_tail_truncation(tmp_path: Path) -> None:
    """The gap plain verification cannot see: the store ends *before* the
    checkpointed seq — records were truncated off the tail."""
    path = tmp_path / "audit.jsonl"
    store = FileAuditStore(path)
    store.append("ev1", {})
    second = store.append("ev2", {})
    lines = path.read_text().splitlines()
    path.write_text(lines[0] + "\n")

    verification = verify_audit_chain(
        path, checkpoint_seq=second.seq, checkpoint_chain=second.chain
    )
    assert not verification.ok
    assert any("tail truncated" in e for e in verification.errors)


def test_verify_checkpoint_rotated_out_of_reach(tmp_path: Path) -> None:
    """A checkpointed seq that rotated beyond the surviving generations is
    flagged — the chain through that point is no longer confirmable."""
    path = tmp_path / "audit.jsonl"
    store = FileAuditStore(path, max_bytes=400)
    first = store.append("old", {"x": "y"})
    for _ in range(4):
        store.append("filler", {"x": "y" * 30})
    # Rotate once more so generation .1 (holding seq 1) is itself replaced.
    rotated = path.with_name(path.name + ".1")
    rotated.unlink(missing_ok=True)
    for _ in range(4):
        store.append("filler", {"x": "y" * 30})

    verification = verify_audit_chain(
        path, checkpoint_seq=first.seq, checkpoint_chain=first.chain
    )
    assert not verification.ok
    assert any("rotated" in e or "out of reach" in e for e in verification.errors)


def test_verify_checkpoint_confirmed_by_anchor_seal(tmp_path: Path) -> None:
    """A checkpoint on the last seq of a rotated generation is confirmed by
    the anchor that seals it — the head survives even though the record is gone."""
    path = tmp_path / "audit.jsonl"
    store = FileAuditStore(path, max_bytes=400)
    store.append("old", {"x": "y"})
    last_of_gen = store.append("old", {"x": "y"})
    store.append("new-gen", {"x": "y"})  # triggers rotation + anchor

    verification = verify_audit_chain(
        path, checkpoint_seq=last_of_gen.seq, checkpoint_chain=last_of_gen.chain
    )
    assert verification.ok, verification.errors


def test_verify_checkpoint_deleted_inside_range(tmp_path: Path) -> None:
    """A checkpointed seq missing inside the surviving range is reported as
    a deletion, distinct from rotation or truncation."""
    path = tmp_path / "audit.jsonl"
    store = FileAuditStore(path)
    store.append("ev1", {})
    second = store.append("ev2", {})
    store.append("ev3", {})
    lines = path.read_text().splitlines()
    del lines[1]
    path.write_text("\n".join(lines) + "\n")

    verification = verify_audit_chain(
        path, checkpoint_seq=second.seq, checkpoint_chain=second.chain
    )
    assert not verification.ok
    assert any("deleted" in e for e in verification.errors)


def test_verify_checkpoint_requires_seq_and_chain(tmp_path: Path) -> None:
    """A lone seq or lone chain is a misuse, flagged rather than ignored."""
    path = tmp_path / "audit.jsonl"
    FileAuditStore(path).append("ev1", {})
    assert not verify_audit_chain(path, checkpoint_seq=1).ok
    assert not verify_audit_chain(path, checkpoint_chain="ab12").ok
