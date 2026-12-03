"""Tests for comms ingestion with consent (moat phase 6)."""

from __future__ import annotations

import hashlib
import hmac
import json
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from api.server import create_app
from pmcursor.artifacts import FileArtifactStore
from pmcursor.comms import (
    comms_opt_in,
    list_comms_events,
    parse_notion_event,
    parse_slack_event,
    record_comms_event,
    set_comms_opt_in,
    verify_notion_signature,
    verify_slack_signature,
)
from pmcursor.tenancy import OrgRegistry

ADMIN = {"Authorization": "Bearer admintoken"}
SLACK_SECRET = "slack-signing-secret"
NOTION_SECRET = "notion-webhook-secret"


def _registry(tmp_path: Path, org_ids: list[str]) -> OrgRegistry:
    reg = OrgRegistry(tmp_path / "orgs.json")
    for oid in org_ids:
        reg.create_org(oid, org_id=oid)
    return reg


def _slack_sig(body: bytes, ts: str, secret: str = SLACK_SECRET) -> str:
    basestring = f"v0:{ts}:".encode() + body
    return "v0=" + hmac.new(
        secret.encode(), basestring, hashlib.sha256
    ).hexdigest()


def test_opt_in_upsert_and_read(tmp_path: Path) -> None:
    store = FileArtifactStore(tmp_path / "a.json")
    r1 = set_comms_opt_in(store, "acme", opted_in=True)
    assert comms_opt_in(store, "acme") is True
    r2 = set_comms_opt_in(store, "acme", opted_in=False)
    assert comms_opt_in(store, "acme") is False
    assert r1.artifact_id == r2.artifact_id


def test_verify_slack_signature() -> None:
    body = b'{"type":"event_callback"}'
    ts = str(int(time.time()))
    sig = _slack_sig(body, ts)
    assert verify_slack_signature(body, ts, sig, SLACK_SECRET)
    assert not verify_slack_signature(body, ts, sig, "wrong-secret")
    assert not verify_slack_signature(body, ts, "v0=bad", SLACK_SECRET)
    # Replay window: a timestamp far in the past is rejected.
    old_ts = str(int(time.time()) - 400)
    old_sig = _slack_sig(body, old_ts)
    assert not verify_slack_signature(body, old_ts, old_sig, SLACK_SECRET)
    # Tampered body fails.
    assert not verify_slack_signature(b"{}", ts, sig, SLACK_SECRET)


def test_verify_notion_signature() -> None:
    body = b'{"type":"page.content_updated"}'
    sig = hmac.new(NOTION_SECRET.encode(), body, hashlib.sha256).hexdigest()
    assert verify_notion_signature(body, sig, NOTION_SECRET)
    assert not verify_notion_signature(body, sig, "other-secret")
    assert not verify_notion_signature(body, "", NOTION_SECRET)


def test_parse_slack_event() -> None:
    data = {
        "type": "event_callback",
        "event_id": "Ev123",
        "event": {
            "type": "message",
            "channel": "C001",
            "user": "U001",
            "ts": "1700000000.0001",
            "text": "  shipped   the invoice pipeline  ",
        },
    }
    s = parse_slack_event(data)
    assert s is not None
    assert s.provider == "slack"
    assert s.event_type == "message"
    assert s.external_id == "Ev123"
    assert s.channel == "C001"
    assert s.actor == "U001"
    assert s.excerpt == "shipped the invoice pipeline"
    # Non-event envelopes and bookkeeping events are ignored.
    assert parse_slack_event({"type": "url_verification"}) is None
    assert (
        parse_slack_event(
            {
                "type": "event_callback",
                "event": {"type": "reaction_added"},
            }
        )
        is None
    )


def test_parse_notion_event() -> None:
    data = {
        "id": "evt-1",
        "type": "page.content_updated",
        "timestamp": "2024-01-01T00:00:00Z",
        "entity": {"id": "page-9"},
    }
    s = parse_notion_event(data)
    assert s is not None
    assert s.provider == "notion"
    assert s.event_type == "page.content_updated"
    assert s.channel == "page-9"
    assert parse_notion_event({"verification_token": "x"}) is None


def test_record_and_list_events(tmp_path: Path) -> None:
    store = FileArtifactStore(tmp_path / "a.json")
    summary = parse_slack_event(
        {
            "type": "event_callback",
            "event_id": "Ev1",
            "event": {"type": "message", "text": "hi", "channel": "C"},
        }
    )
    assert summary is not None
    view = record_comms_event(store, "acme", summary)
    assert view.artifact_id.startswith("COM-")
    events = list_comms_events(store, "acme")
    assert len(events) == 1
    assert events[0].provider == "slack"
    assert list_comms_events(store, "acme", provider="notion") == []


def _app(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[TestClient, OrgRegistry, FileArtifactStore]:
    monkeypatch.setenv("PMCURSOR_SLACK_SIGNING_SECRET", SLACK_SECRET)
    monkeypatch.setenv("PMCURSOR_NOTION_WEBHOOK_SECRET", NOTION_SECRET)
    reg = _registry(tmp_path, ["acme"])
    store = FileArtifactStore(tmp_path / "a.json")
    app = create_app(
        api_token="admintoken",
        org_registry=reg,
        artifact_store=store,
        run_history_store=None,
    )
    return TestClient(app), reg, store


def test_comms_opt_in_endpoint_auth(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, reg, _ = _app(tmp_path, monkeypatch)
    assert (
        client.put("/v1/comms/opt-in", json={"opted_in": True}).status_code
        == 401
    )
    member_key = reg.issue_key("acme", label="m", role="member")
    member = client.put(
        "/v1/comms/opt-in",
        json={"opted_in": True},
        headers={"Authorization": f"Bearer {member_key}"},
    )
    assert member.status_code == 403
    ok = client.put(
        "/v1/comms/opt-in",
        json={"opted_in": True, "org_id": "acme"},
        headers=ADMIN,
    )
    assert ok.status_code == 200
    assert ok.json()["opted_in"] is True


def test_slack_webhook_flow(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, _, _ = _app(tmp_path, monkeypatch)
    payload = {
        "type": "event_callback",
        "event_id": "Ev42",
        "event": {
            "type": "message",
            "channel": "C1",
            "user": "U1",
            "ts": "1700000000.0",
            "text": "please verify the export endpoint",
        },
    }
    body = json.dumps(payload).encode()
    ts = str(int(time.time()))

    # Bad signature → 401.
    bad = client.post(
        "/v1/webhooks/slack",
        content=body,
        headers={
            "Content-Type": "application/json",
            "X-Slack-Signature": "v0=deadbeef",
            "X-Slack-Request-Timestamp": ts,
        },
    )
    assert bad.status_code == 401

    # url_verification challenge works without opt-in.
    challenge_body = json.dumps(
        {"type": "url_verification", "challenge": "chal-1"}
    ).encode()
    chal = client.post(
        "/v1/webhooks/slack",
        content=challenge_body,
        headers={
            "Content-Type": "application/json",
            "X-Slack-Signature": _slack_sig(challenge_body, ts),
            "X-Slack-Request-Timestamp": ts,
        },
    )
    assert chal.status_code == 200
    assert chal.json()["challenge"] == "chal-1"

    # Signed event without opt-in → ignored, nothing stored.
    ignored = client.post(
        "/v1/webhooks/slack?org_id=acme",
        content=body,
        headers={
            "Content-Type": "application/json",
            "X-Slack-Signature": _slack_sig(body, ts),
            "X-Slack-Request-Timestamp": ts,
        },
    )
    assert ignored.status_code == 200
    assert ignored.json()["status"] == "ignored"

    # Opt in, then the same event records.
    client.put(
        "/v1/comms/opt-in",
        json={"opted_in": True, "org_id": "acme"},
        headers=ADMIN,
    )
    recorded = client.post(
        "/v1/webhooks/slack?org_id=acme",
        content=body,
        headers={
            "Content-Type": "application/json",
            "X-Slack-Signature": _slack_sig(body, ts),
            "X-Slack-Request-Timestamp": ts,
        },
    )
    assert recorded.status_code == 200
    assert recorded.json()["status"] == "recorded"
    artifact_id = recorded.json()["artifact_id"]
    assert artifact_id.startswith("COM-")

    # Duplicate delivery id → deduplicated.
    dup = client.post(
        "/v1/webhooks/slack?org_id=acme",
        content=body,
        headers={
            "Content-Type": "application/json",
            "X-Slack-Signature": _slack_sig(body, ts),
            "X-Slack-Request-Timestamp": ts,
        },
    )
    assert dup.json()["status"] == "duplicate"

    # Events endpoint lists it for the org.
    events = client.get("/v1/comms/events?org_id=acme", headers=ADMIN)
    assert events.status_code == 200
    evs = events.json()["events"]
    assert any(e["artifact_id"] == artifact_id for e in evs)
    assert events.json()["opted_in"] is True


def test_notion_webhook_flow(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, _, _ = _app(tmp_path, monkeypatch)
    # Handshake echoes the verification token before consent.
    hs = json.dumps({"verification_token": "vtok-1"}).encode()
    hs_sig = hmac.new(NOTION_SECRET.encode(), hs, hashlib.sha256).hexdigest()
    resp = client.post(
        "/v1/webhooks/notion",
        content=hs,
        headers={
            "Content-Type": "application/json",
            "X-Notion-Signature": hs_sig,
        },
    )
    assert resp.status_code == 200
    assert resp.json()["verification_token"] == "vtok-1"

    # Signed event without opt-in → ignored.
    ev = json.dumps(
        {"id": "e1", "type": "page.content_updated", "timestamp": "t"}
    ).encode()
    ev_sig = hmac.new(NOTION_SECRET.encode(), ev, hashlib.sha256).hexdigest()
    resp = client.post(
        "/v1/webhooks/notion?org_id=acme",
        content=ev,
        headers={
            "Content-Type": "application/json",
            "X-Notion-Signature": ev_sig,
        },
    )
    assert resp.json()["status"] == "ignored"

    client.put(
        "/v1/comms/opt-in",
        json={"opted_in": True, "org_id": "acme"},
        headers=ADMIN,
    )
    resp = client.post(
        "/v1/webhooks/notion?org_id=acme",
        content=ev,
        headers={
            "Content-Type": "application/json",
            "X-Notion-Signature": ev_sig,
        },
    )
    assert resp.json()["status"] == "recorded"
