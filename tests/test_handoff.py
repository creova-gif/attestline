"""Tests for the Keelway handoff bridge (M51)."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Self

import pytest
from fastapi.testclient import TestClient

from api.server import create_app
from attestline.artifacts import (
    Artifact,
    ArtifactStore,
    ArtifactStoreError,
    EvidenceLink,
    FileArtifactStore,
    SQLiteArtifactStore,
)
from attestline.handoff import (
    HandoffError,
    build_task_arguments,
    handoff_requirement,
)
from attestline.tenancy import OrgRegistry

ADMIN = {"Authorization": "Bearer admintoken"}


class FakeGateway:
    """Scripted KeelwayGateway — returns queued responses or raises."""

    def __init__(self, response: dict[str, Any] | Exception | None = None) -> None:
        self.response = (
            response
            if response is not None
            else {"jsonrpc": "2.0", "id": "x", "result": {"content": []}}
        )
        self.calls: list[dict[str, Any]] = []

    def call_tool(self, name: str, arguments: dict[str, Any], trace_id: str) -> dict[str, Any]:
        self.calls.append({"name": name, "arguments": arguments, "trace_id": trace_id})
        if isinstance(self.response, Exception):
            raise self.response
        return self.response


def _file_store(tmp_path: Path) -> FileArtifactStore:
    return FileArtifactStore(tmp_path / "artifacts.json")


def _sqlite_store(tmp_path: Path) -> SQLiteArtifactStore:
    return SQLiteArtifactStore(tmp_path / "artifacts.db")


@pytest.fixture(params=[_file_store, _sqlite_store], ids=["file", "sqlite"])
def store(request: Any, tmp_path: Path) -> ArtifactStore:
    built: ArtifactStore = request.param(tmp_path)
    return built


def _req(store: ArtifactStore, org: str = "acme", title: str = "req") -> Artifact:
    art = store.create_artifact(
        org,
        "requirement",
        title,
        product="web",
        body="do the thing",
        attrs={"reach": 100, "impact": 2, "confidence": 0.5, "effort": 1},
        created_by="t",
    )
    store.add_link(
        org,
        art.artifact_id,
        EvidenceLink(kind="contract", ref="src/x.py:10", verified_at="2026-01-01T00:00:00Z"),
    )
    return art


def test_handoff_dispatched_stamps_receipt(store: ArtifactStore) -> None:
    art = _req(store)
    gw = FakeGateway()
    receipt = handoff_requirement(
        store,
        "acme",
        art.artifact_id,
        gateway=gw,
        tool="tasks__create_task",
    )
    assert receipt.status == "dispatched"
    assert receipt.trace_id and len(receipt.trace_id) == 32
    assert receipt.at

    updated = store.get_artifact("acme", art.artifact_id)
    assert updated is not None
    handoff = updated.attrs["handoff"]
    assert handoff["status"] == "dispatched"
    assert handoff["tool"] == "tasks__create_task"
    assert handoff["trace_id"] == receipt.trace_id

    # evidence snapshot + keelway receipt link
    call = gw.calls[0]
    task = call["arguments"]["task"]
    assert task["artifact_id"] == art.artifact_id
    assert task["title"] == "req"
    assert task["evidence"][0]["ref"] == "src/x.py:10"
    assert task["evidence"][0]["verified_at"] == "2026-01-01T00:00:00Z"
    assert call["trace_id"] == receipt.trace_id
    assert any(
        l.kind == "external" and l.ref == f"keelway:{receipt.trace_id}" for l in updated.links
    )


def test_handoff_iserror_result_is_not_dispatched(store: ArtifactStore) -> None:
    art = _req(store)
    gw = FakeGateway(
        {
            "jsonrpc": "2.0",
            "id": "x",
            "result": {
                "content": [{"type": "text", "text": "Tool execution failed: disk full"}],
                "isError": True,
            },
        }
    )
    receipt = handoff_requirement(
        store, "acme", art.artifact_id, gateway=gw, tool="tasks__create_task"
    )
    assert receipt.status == "gateway_error"
    assert "disk full" in receipt.detail
    updated = store.get_artifact("acme", art.artifact_id)
    assert updated is not None
    assert updated.attrs["handoff"]["status"] == "gateway_error"
    assert not any(l.ref.startswith("keelway:") for l in updated.links)


def test_handoff_policy_denied(store: ArtifactStore) -> None:
    art = _req(store)
    gw = FakeGateway(
        {
            "jsonrpc": "2.0",
            "id": "x",
            "error": {
                "code": -32000,
                "message": "PolicyDenied",
                "data": {"reason": "no permit"},
            },
        }
    )
    receipt = handoff_requirement(
        store, "acme", art.artifact_id, gateway=gw, tool="tasks__create_task"
    )
    assert receipt.status == "policy_denied"
    assert receipt.detail == "no permit"
    updated = store.get_artifact("acme", art.artifact_id)
    assert updated is not None
    assert updated.attrs["handoff"]["status"] == "policy_denied"
    # denied attempts still record trace correlation but no receipt link
    assert not any(l.ref.startswith("keelway:") for l in updated.links)


def test_handoff_approval_denied(store: ArtifactStore) -> None:
    art = _req(store)
    gw = FakeGateway(
        {
            "jsonrpc": "2.0",
            "id": "x",
            "error": {"code": -32005, "message": "ApprovalDenied"},
        }
    )
    receipt = handoff_requirement(
        store, "acme", art.artifact_id, gateway=gw, tool="tasks__create_task"
    )
    assert receipt.status == "approval_denied"


def test_handoff_budget_exceeded(store: ArtifactStore) -> None:
    art = _req(store)
    gw = FakeGateway(
        {
            "jsonrpc": "2.0",
            "id": "x",
            "error": {"code": -32004, "message": "BudgetExceeded"},
        }
    )
    receipt = handoff_requirement(
        store, "acme", art.artifact_id, gateway=gw, tool="tasks__create_task"
    )
    assert receipt.status == "budget_exceeded"


def test_handoff_unreachable_records_attempt(store: ArtifactStore) -> None:
    art = _req(store)
    gw = FakeGateway(HandoffError("connection refused"))
    receipt = handoff_requirement(
        store, "acme", art.artifact_id, gateway=gw, tool="tasks__create_task"
    )
    assert receipt.status == "unreachable"
    assert "connection refused" in receipt.detail
    updated = store.get_artifact("acme", art.artifact_id)
    assert updated is not None
    assert updated.attrs["handoff"]["status"] == "unreachable"


def test_handoff_rejects_non_requirement(store: ArtifactStore) -> None:
    art = store.create_artifact("acme", "source", "feedback", created_by="t")
    with pytest.raises(ArtifactStoreError, match="not requirement"):
        handoff_requirement(
            store,
            "acme",
            art.artifact_id,
            gateway=FakeGateway(),
            tool="tasks__create_task",
        )


def test_handoff_rejects_missing_tool(store: ArtifactStore) -> None:
    art = _req(store)
    with pytest.raises(HandoffError, match="no keelway tool"):
        handoff_requirement(
            store,
            "acme",
            art.artifact_id,
            gateway=FakeGateway(),
            tool="  ",
        )


def test_handoff_missing_artifact(store: ArtifactStore) -> None:
    with pytest.raises(ArtifactStoreError, match="not found"):
        handoff_requirement(
            store,
            "acme",
            "REQ-ghost",
            gateway=FakeGateway(),
            tool="tasks__create_task",
        )


def test_build_task_arguments_extra(store: ArtifactStore) -> None:
    art = _req(store)
    args = build_task_arguments(art, {"priority": "high", "sprint": 12})
    assert args["priority"] == "high"
    assert args["sprint"] == 12
    assert args["task"]["artifact_id"] == art.artifact_id


def _api_client(
    registry: OrgRegistry,
    artifact_store: ArtifactStore,
    gateway: Any,
) -> TestClient:
    return TestClient(
        create_app(
            api_token="admintoken",
            org_registry=registry,
            artifact_store=artifact_store,
            keelway_gateway=gateway,
        )
    )


def test_api_handoff(tmp_path: Path) -> None:
    store = FileArtifactStore(tmp_path / "artifacts.json")
    art = _req(store)
    gw = FakeGateway()
    client = _api_client(OrgRegistry(tmp_path / "orgs.json"), store, gw)

    resp = client.post(
        f"/v1/artifacts/{art.artifact_id}/handoff?org_id=acme",
        json={"tool": "tasks__create_task"},
        headers=ADMIN,
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["status"] == "dispatched"
    assert body["trace_id"] == gw.calls[0]["trace_id"]
    assert body["tool"] == "tasks__create_task"

    # artifact now carries the handoff stamp + receipt link
    got = client.get(f"/v1/artifacts/{art.artifact_id}?org_id=acme", headers=ADMIN)
    assert got.status_code == 200
    view = got.json()
    assert view["attrs"]["handoff"]["status"] == "dispatched"
    assert any(l["ref"].startswith("keelway:") for l in view["links"])


def test_api_handoff_unconfigured(tmp_path: Path) -> None:
    store = FileArtifactStore(tmp_path / "artifacts.json")
    art = _req(store)
    client = _api_client(OrgRegistry(tmp_path / "orgs.json"), store, None)
    # keelway_gateway=None → falls back to env; ensure env is clean
    old_url = os.environ.pop("ATTESTLINE_KEELWAY_URL", None)
    old_tok = os.environ.pop("ATTESTLINE_KEELWAY_TOKEN", None)
    try:
        resp = client.post(
            f"/v1/artifacts/{art.artifact_id}/handoff?org_id=acme",
            json={"tool": "tasks__create_task"},
            headers=ADMIN,
        )
    finally:
        if old_url is not None:
            os.environ["ATTESTLINE_KEELWAY_URL"] = old_url
        if old_tok is not None:
            os.environ["ATTESTLINE_KEELWAY_TOKEN"] = old_tok
    assert resp.status_code == 503
    assert "not configured" in resp.json()["detail"]


def test_api_handoff_wrong_kind(tmp_path: Path) -> None:
    store = FileArtifactStore(tmp_path / "artifacts.json")
    art = store.create_artifact("acme", "source", "fb", created_by="t")
    client = _api_client(OrgRegistry(tmp_path / "orgs.json"), store, FakeGateway())
    resp = client.post(
        f"/v1/artifacts/{art.artifact_id}/handoff?org_id=acme",
        json={"tool": "tasks__create_task"},
        headers=ADMIN,
    )
    assert resp.status_code == 422
    assert "not requirement" in resp.json()["detail"]


def test_api_handoff_requires_auth(tmp_path: Path) -> None:
    store = FileArtifactStore(tmp_path / "artifacts.json")
    art = _req(store)
    client = _api_client(OrgRegistry(tmp_path / "orgs.json"), store, FakeGateway())
    resp = client.post(
        f"/v1/artifacts/{art.artifact_id}/handoff?org_id=acme",
        json={"tool": "tasks__create_task"},
    )
    assert resp.status_code == 401


def test_http_gateway_request_shape(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """HttpKeelwayGateway emits a well-formed MCP tools/call envelope."""
    import urllib.request

    from attestline.handoff import HttpKeelwayGateway

    captured: dict[str, Any] = {}

    class _Resp:
        def __enter__(self) -> Self:
            return self

        def __exit__(self, *a: object) -> None:
            return None

        def read(self, n: int = -1) -> bytes:
            return json.dumps({"jsonrpc": "2.0", "id": "x", "result": {"ok": True}}).encode()

    def fake_urlopen(req: urllib.request.Request, timeout: float = 0) -> _Resp:
        captured["url"] = req.full_url
        captured["headers"] = dict(req.header_items())
        data = req.data
        assert isinstance(data, (bytes, bytearray))
        captured["body"] = json.loads(bytes(data).decode())
        return _Resp()

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    gw = HttpKeelwayGateway("http://127.0.0.1:9999", "tok")
    out = gw.call_tool("tasks__create_task", {"task": {"x": 1}}, "ab" * 16)
    assert out["result"] == {"ok": True}
    assert captured["url"] == "http://127.0.0.1:9999/mcp"
    assert captured["body"]["method"] == "tools/call"
    assert captured["body"]["params"]["name"] == "tasks__create_task"
    assert captured["headers"]["Traceparent"].startswith("00-")
    assert captured["headers"]["Authorization"] == "Bearer tok"
