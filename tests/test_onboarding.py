"""Tests for the onboarding checklist (M54)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from api.server import create_app
from attestline.artifacts import (
    Artifact,
    ArtifactStore,
    EvidenceLink,
    FileArtifactStore,
    SQLiteArtifactStore,
)
from attestline.cli import main as cli_main
from attestline.onboarding import compute_onboarding
from attestline.tenancy import OrgRegistry

ADMIN = {"Authorization": "Bearer admintoken"}
STAMP = "2025-01-01T00:00:00+00:00"


def _file_store(tmp_path: Path) -> FileArtifactStore:
    return FileArtifactStore(tmp_path / "artifacts.json")


def _sqlite_store(tmp_path: Path) -> SQLiteArtifactStore:
    return SQLiteArtifactStore(tmp_path / "artifacts.db")


@pytest.fixture(params=[_file_store, _sqlite_store], ids=["file", "sqlite"])
def store(request: Any, tmp_path: Path) -> ArtifactStore:
    built: ArtifactStore = request.param(tmp_path)
    return built


def _mk(
    store: ArtifactStore,
    org: str,
    kind: str,
    title: str,
    *,
    attrs: dict[str, Any] | None = None,
    links: list[EvidenceLink] | None = None,
) -> Artifact:
    return store.create_artifact(
        org,
        kind,  # type: ignore[arg-type]
        title,
        product="web",
        attrs=attrs or {},
        links=links or [],
        created_by="t",
    )


def test_empty_org(store: ArtifactStore) -> None:
    status = compute_onboarding(store, "acme")
    assert status.org_id == "acme"
    assert status.complete == 0
    assert status.total == 9
    assert status.next_step == "feedback_ingested"
    assert all(not step.done for step in status.steps)
    assert status.steps[0].command.startswith("attestline artifacts ingest")


def test_partial_progress(store: ArtifactStore) -> None:
    src = _mk(store, "acme", "source", "feedback-1")
    req = _mk(
        store,
        "acme",
        "requirement",
        "REQ-1",
        attrs={
            "reach": 10,
            "impact": "medium",
            "confidence": 80,
            "effort": 1,
        },
        links=[EvidenceLink(kind="artifact", ref=src.artifact_id)],
    )

    status = compute_onboarding(store, "acme")
    by_key = {s.key: s for s in status.steps}
    assert by_key["feedback_ingested"].done
    assert by_key["feedback_ingested"].detail == src.artifact_id
    assert by_key["requirement_created"].done
    assert by_key["requirement_created"].detail == req.artifact_id
    assert by_key["evidence_linked"].done
    assert by_key["evidence_linked"].detail == req.artifact_id
    # No verified_at stamp → verification step still open.
    assert not by_key["evidence_verified"].done
    # RICE attrs complete → prioritized done.
    assert by_key["prioritized"].done
    assert by_key["prioritized"].detail == req.artifact_id
    assert status.next_step == "evidence_verified"
    assert "--verify" in status.next_command
    assert status.complete == 4


def test_verified_link_completes_step(store: ArtifactStore) -> None:
    src = _mk(store, "acme", "source", "feedback")
    _mk(
        store,
        "acme",
        "requirement",
        "REQ",
        links=[
            EvidenceLink(
                kind="artifact",
                ref=src.artifact_id,
                verified_at=STAMP,
            )
        ],
    )
    status = compute_onboarding(store, "acme")
    by_key = {s.key: s for s in status.steps}
    assert by_key["evidence_verified"].done
    assert by_key["evidence_verified"].detail


def test_full_chain(store: ArtifactStore) -> None:
    src = _mk(store, "acme", "source", "feedback")
    req = _mk(
        store,
        "acme",
        "requirement",
        "REQ",
        attrs={
            "reach": 5,
            "impact": "low",
            "confidence": 50,
            "effort": 1,
        },
        links=[
            EvidenceLink(
                kind="artifact",
                ref=src.artifact_id,
                verified_at=STAMP,
            )
        ],
    )
    _mk(
        store,
        "acme",
        "roadmap_item",
        "item",
        attrs={"horizon": "now"},
        links=[EvidenceLink(kind="artifact", ref=req.artifact_id)],
    )
    _mk(store, "acme", "release", "v1")
    _mk(store, "acme", "decision", "use-postgres")
    # Handoff stamp — what handoff_requirement writes on dispatch.
    _mk(
        store,
        "acme",
        "requirement",
        "REQ-2",
        attrs={
            "handoff": {
                "status": "dispatched",
                "trace_id": "abc",
                "at": STAMP,
            }
        },
    )

    status = compute_onboarding(store, "acme")
    assert status.complete == status.total == 9
    assert status.next_step is None
    assert status.next_command == ""


def test_handoff_needs_dispatched_status(store: ArtifactStore) -> None:
    _mk(
        store,
        "acme",
        "requirement",
        "REQ",
        attrs={"handoff": {"status": "policy_denied"}},
    )
    status = compute_onboarding(store, "acme")
    by_key = {s.key: s for s in status.steps}
    assert not by_key["handed_off"].done


def test_org_isolation(store: ArtifactStore) -> None:
    _mk(store, "other", "source", "their-feedback")
    status = compute_onboarding(store, "acme")
    assert status.complete == 0
    assert status.next_step == "feedback_ingested"


def _api_client(registry: OrgRegistry, artifact_store: ArtifactStore) -> TestClient:
    return TestClient(
        create_app(
            api_token="admintoken",
            org_registry=registry,
            artifact_store=artifact_store,
        )
    )


def test_api_onboarding_endpoint(tmp_path: Path) -> None:
    store = FileArtifactStore(tmp_path / "artifacts.json")
    client = _api_client(OrgRegistry(tmp_path / "orgs.json"), store)

    res = client.get("/v1/onboarding", headers=ADMIN)
    assert res.status_code == 200
    body = res.json()
    assert body["org_id"] == "default"
    assert body["total"] == 9
    assert body["complete"] == 0
    assert body["next_step"] == "feedback_ingested"
    assert len(body["steps"]) == 9

    client.post(
        "/v1/artifacts",
        json={"kind": "source", "title": "fb", "product": "web"},
        headers=ADMIN,
    )
    res2 = client.get("/v1/onboarding", headers=ADMIN)
    body2 = res2.json()
    assert body2["complete"] == 1
    assert body2["next_step"] == "requirement_created"
    src_step = next(s for s in body2["steps"] if s["key"] == "feedback_ingested")
    assert src_step["done"] is True
    assert src_step["detail"].startswith("SRC-")


def test_cli_onboard(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    store_path = str(tmp_path / "artifacts.json")

    rc = cli_main(
        [
            "artifacts",
            "create",
            "--store",
            store_path,
            "--org-id",
            "acme",
            "--kind",
            "source",
            "--title",
            "feedback",
            "--product",
            "web",
        ]
    )
    assert rc == 0
    capsys.readouterr()

    assert cli_main(["onboard", "--store", store_path, "--org-id", "acme"]) == 0
    out = capsys.readouterr().out
    assert "1/9 steps" in out
    assert "[x] Ingest customer feedback" in out
    assert "next: requirement_created" in out

    assert (
        cli_main(
            [
                "onboard",
                "--store",
                store_path,
                "--org-id",
                "acme",
                "--json",
            ]
        )
        == 0
    )
    status = json.loads(capsys.readouterr().out)
    assert status["org_id"] == "acme"
    assert status["complete"] == 1
    assert status["next_step"] == "requirement_created"
