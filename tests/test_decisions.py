"""Tests for the decision log and supersession (M50)."""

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
    ArtifactStoreError,
    FileArtifactStore,
    SQLiteArtifactStore,
)
from attestline.cli import main as cli_main
from attestline.decisions import decision_log, supersede_decision
from attestline.tenancy import OrgRegistry

ADMIN = {"Authorization": "Bearer admintoken"}


def _file_store(tmp_path: Path) -> FileArtifactStore:
    return FileArtifactStore(tmp_path / "artifacts.json")


def _sqlite_store(tmp_path: Path) -> SQLiteArtifactStore:
    return SQLiteArtifactStore(tmp_path / "artifacts.db")


@pytest.fixture(params=[_file_store, _sqlite_store], ids=["file", "sqlite"])
def store(request: Any, tmp_path: Path) -> ArtifactStore:
    built: ArtifactStore = request.param(tmp_path)
    return built


def _dec(
    store: ArtifactStore,
    org: str,
    title: str,
    status: str | None = None,
    **attrs: Any,
) -> Artifact:
    if status is not None:
        attrs["status"] = status
    return store.create_artifact(org, "decision", title, product="web", attrs=attrs, created_by="t")


def test_log_defaults_accepted(store: ArtifactStore) -> None:
    _dec(store, "acme", "use postgres")
    log = decision_log(store, "acme")
    assert log.counts == {"accepted": 1}
    assert len(log.current) == 1
    assert log.historical == []


def test_supersede_chain(store: ArtifactStore) -> None:
    d1 = _dec(store, "acme", "old decision", status="accepted")
    d2 = _dec(store, "acme", "new decision", status="proposed")

    old, new = supersede_decision(store, "acme", d1.artifact_id, d2.artifact_id)
    assert old.attrs["status"] == "superseded"
    assert old.attrs["superseded_by"] == d2.artifact_id
    # Proposed successor is accepted by the transition.
    assert new.attrs["status"] == "accepted"
    # The supersession edge is graph data.
    assert any(l.kind == "artifact" and l.ref == d2.artifact_id for l in old.links)

    log = decision_log(store, "acme")
    assert log.counts == {"superseded": 1, "accepted": 1}
    assert len(log.current) == 1
    assert log.current[0].artifact_id == d2.artifact_id
    hist = log.historical[0]
    assert hist.superseded_by == d2.artifact_id
    assert log.current[0].supersedes == [d1.artifact_id]


def test_supersede_rejections(store: ArtifactStore) -> None:
    d1 = _dec(store, "acme", "d1")
    d2 = _dec(store, "acme", "d2")
    req = store.create_artifact("acme", "requirement", "not a decision", created_by="t")

    with pytest.raises(ArtifactStoreError, match="not decision"):
        supersede_decision(store, "acme", d1.artifact_id, req.artifact_id)
    with pytest.raises(ArtifactStoreError, match="itself"):
        supersede_decision(store, "acme", d1.artifact_id, d1.artifact_id)
    with pytest.raises(ArtifactStoreError, match="not found"):
        supersede_decision(store, "acme", "DEC-nope", d2.artifact_id)

    # Superseding an already-superseded decision fails.
    supersede_decision(store, "acme", d1.artifact_id, d2.artifact_id)
    d3 = _dec(store, "acme", "d3")
    with pytest.raises(ArtifactStoreError, match="already superseded"):
        supersede_decision(store, "acme", d1.artifact_id, d3.artifact_id)
    # And a superseded decision can't be a successor.
    with pytest.raises(ArtifactStoreError, match="itself superseded"):
        supersede_decision(store, "acme", d3.artifact_id, d1.artifact_id)


def test_supersede_cycle_rejected(store: ArtifactStore) -> None:
    d1 = _dec(store, "acme", "d1")
    d2 = _dec(store, "acme", "d2")
    supersede_decision(store, "acme", d1.artifact_id, d2.artifact_id)
    # d3 proposed; chain d2->? none yet. Make d3 supersede... craft cycle:
    # d1 superseded by d2; now try d2 superseded by d1 → d1 is superseded
    # so successor check fails first. Build a real cycle via attrs:
    d3 = _dec(store, "acme", "d3")
    # d3 -> d1 would chain into superseded d1 (rejected). Instead verify
    # cycle detection: manually set d2.superseded_by=d3 then d3->d2.
    store.update_artifact(
        "acme", d2.artifact_id, attrs={**d2.attrs, "superseded_by": d3.artifact_id}
    )
    with pytest.raises(ArtifactStoreError, match="cycle"):
        supersede_decision(store, "acme", d3.artifact_id, d2.artifact_id)


def _api_client(registry: OrgRegistry, artifact_store: ArtifactStore) -> TestClient:
    return TestClient(
        create_app(
            api_token="admintoken",
            org_registry=registry,
            artifact_store=artifact_store,
        )
    )


def test_api_decisions(tmp_path: Path) -> None:
    store = FileArtifactStore(tmp_path / "artifacts.json")
    client = _api_client(OrgRegistry(tmp_path / "orgs.json"), store)

    d1 = client.post(
        "/v1/artifacts",
        json={
            "kind": "decision",
            "title": "DEC-old",
            "product": "web",
            "org_id": "acme",
        },
        headers=ADMIN,
    ).json()
    d2 = client.post(
        "/v1/artifacts",
        json={
            "kind": "decision",
            "title": "DEC-new",
            "product": "web",
            "org_id": "acme",
            "attrs": {"status": "proposed"},
        },
        headers=ADMIN,
    ).json()

    log = client.get("/v1/artifacts/decisions?org_id=acme", headers=ADMIN)
    assert log.status_code == 200
    assert log.json()["counts"] == {"accepted": 1, "proposed": 1}

    sup = client.post(
        "/v1/artifacts/decisions/supersede?org_id=acme",
        json={
            "artifact_id": d1["artifact_id"],
            "superseded_by": d2["artifact_id"],
        },
        headers=ADMIN,
    )
    assert sup.status_code == 200
    assert sup.json()["old"]["attrs"]["status"] == "superseded"
    assert sup.json()["new"]["attrs"]["status"] == "accepted"

    log2 = client.get("/v1/artifacts/decisions?org_id=acme", headers=ADMIN)
    body = log2.json()
    assert body["counts"] == {"superseded": 1, "accepted": 1}
    assert len(body["current"]) == 1
    assert len(body["historical"]) == 1

    bad = client.post(
        "/v1/artifacts/decisions/supersede?org_id=acme",
        json={"artifact_id": "DEC-nope", "superseded_by": d2["artifact_id"]},
        headers=ADMIN,
    )
    assert bad.status_code == 422


def test_cli_decisions(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    store_path = str(tmp_path / "artifacts.json")

    def _mk(title: str) -> str:
        assert (
            cli_main(
                [
                    "artifacts",
                    "create",
                    "--store",
                    store_path,
                    "--org-id",
                    "acme",
                    "--kind",
                    "decision",
                    "--title",
                    title,
                    "--product",
                    "web",
                ]
            )
            == 0
        )
        return capsys.readouterr().out.split("\t")[0].strip()

    d1 = _mk("DEC-cli-old")
    d2 = _mk("DEC-cli-new")
    capsys.readouterr()

    assert (
        cli_main(
            [
                "artifacts",
                "supersede",
                "--store",
                store_path,
                "--org-id",
                "acme",
                "--artifact-id",
                d1,
                "--superseded-by",
                d2,
            ]
        )
        == 0
    )
    out = capsys.readouterr().out
    assert "superseded" in out and d2 in out

    assert (
        cli_main(
            [
                "artifacts",
                "decisions",
                "--store",
                store_path,
                "--org-id",
                "acme",
            ]
        )
        == 0
    )
    out = capsys.readouterr().out
    assert "superseded" in out and "accepted" in out

    assert (
        cli_main(
            [
                "artifacts",
                "decisions",
                "--store",
                store_path,
                "--org-id",
                "acme",
                "--json",
            ]
        )
        == 0
    )
    payload = json.loads(capsys.readouterr().out)
    assert payload["counts"] == {"superseded": 1, "accepted": 1}
    assert len(payload["current"]) == 1

    # Missing args → exit 2.
    assert (
        cli_main(
            [
                "artifacts",
                "supersede",
                "--store",
                store_path,
                "--org-id",
                "acme",
            ]
        )
        == 2
    )
