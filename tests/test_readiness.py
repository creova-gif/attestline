"""Tests for release readiness reports (M47)."""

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
from attestline.models import RepoMap, TelemetryContract
from attestline.readiness import compute_readiness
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


def _repo_map(files: list[str], events: list[str] | None = None) -> RepoMap:
    return RepoMap(
        repo_root=".",
        indexed_files=files,
        telemetry=[
            TelemetryContract(
                event_name=e,
                source_kind="track_event",
                file_path="app.py",
                line=1,
            )
            for e in (events or [])
        ],
    )


def _req(store: ArtifactStore, org: str, title: str, **attrs: Any) -> Artifact:
    return store.create_artifact(
        org,
        "requirement",
        title,
        product="web",
        attrs=attrs,
        created_by="t",
    )


def _release(store: ArtifactStore, org: str, *req_ids: str) -> Artifact:
    return store.create_artifact(
        org,
        "release",
        "v1.0",
        product="web",
        links=[EvidenceLink(kind="artifact", ref=rid) for rid in req_ids],
        created_by="t",
    )


def test_no_scope(store: ArtifactStore) -> None:
    rel = store.create_artifact("acme", "release", "v0", product="web", created_by="t")
    report = compute_readiness(store, "acme", rel)
    assert report.verdict == "no_scope"
    assert report.requirements == []


def test_ready_requirement(store: ArtifactStore) -> None:
    req = _req(store, "acme", "REQ-A")
    src = store.create_artifact("acme", "source", "feedback", product="web", created_by="t")
    store.add_link(
        "acme",
        req.artifact_id,
        EvidenceLink(kind="artifact", ref=src.artifact_id, verified_at=STAMP),
    )
    rel = _release(store, "acme", req.artifact_id)

    report = compute_readiness(store, "acme", rel)
    assert report.verdict == "ready"
    assert report.counts == {"ready": 1}
    rq = report.requirements[0]
    assert rq.status == "ready"
    assert rq.verified_links == 1
    assert rq.score is None  # no RICE attrs declared
    assert "reach" in rq.missing_factors


def test_at_risk_and_no_evidence(store: ArtifactStore) -> None:
    inferred = _req(store, "acme", "REQ-inferred")
    store.add_link(
        "acme",
        inferred.artifact_id,
        EvidenceLink(kind="external", ref="https://x.dev"),
    )
    bare = _req(store, "acme", "REQ-bare")
    rel = _release(store, "acme", inferred.artifact_id, bare.artifact_id)

    report = compute_readiness(store, "acme", rel)
    # bare requirement has zero links → not_ready overall.
    assert report.verdict == "not_ready"
    assert report.counts == {"at_risk": 1, "no_evidence": 1}
    assert report.requirements[0].status == "at_risk"
    assert report.requirements[1].status == "no_evidence"


def test_stale_link_marks_at_risk(store: ArtifactStore, tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "app.py").write_text("x = 1\n", encoding="utf-8")
    rmap = _repo_map(["app.py"])

    req = _req(store, "acme", "REQ-stale")
    store.add_link(
        "acme",
        req.artifact_id,
        EvidenceLink(kind="contract", ref="gone.py:1", verified_at=STAMP),
    )
    rel = _release(store, "acme", req.artifact_id)

    report = compute_readiness(store, "acme", rel, repo_map=rmap, repo_root=repo)
    assert report.verdict == "at_risk"
    rq = report.requirements[0]
    assert rq.status == "at_risk"
    assert rq.stale_links == 1


def test_non_requirement_links_skipped(store: ArtifactStore) -> None:
    insight = store.create_artifact("acme", "insight", "not a req", product="web", created_by="t")
    rel = _release(store, "acme", insight.artifact_id)
    report = compute_readiness(store, "acme", rel)
    assert report.verdict == "no_scope"


def test_score_reported_when_factors_present(store: ArtifactStore) -> None:
    req = _req(
        store,
        "acme",
        "REQ-scored",
        reach=100,
        impact=2,
        confidence=80,
        effort=2,
    )
    store.add_link(
        "acme",
        req.artifact_id,
        EvidenceLink(kind="contract", ref="app.py", verified_at=STAMP),
    )
    rel = _release(store, "acme", req.artifact_id)
    report = compute_readiness(store, "acme", rel)
    # contract ref without repo context → unknown, still at_risk? No:
    # unknown is not verified → at_risk per _status_for (verified==0,
    # links exist).
    rq = report.requirements[0]
    assert rq.unknown_links == 1
    assert rq.status == "at_risk"
    assert rq.score == 80.0  # 100*2*0.8/2


def _api_client(registry: OrgRegistry, artifact_store: ArtifactStore) -> TestClient:
    return TestClient(
        create_app(
            api_token="admintoken",
            org_registry=registry,
            artifact_store=artifact_store,
        )
    )


def test_api_readiness_endpoint(tmp_path: Path) -> None:
    store = FileArtifactStore(tmp_path / "artifacts.json")
    client = _api_client(OrgRegistry(tmp_path / "orgs.json"), store)

    req = client.post(
        "/v1/artifacts",
        json={
            "kind": "requirement",
            "title": "REQ",
            "product": "web",
            "attrs": {
                "reach": 50,
                "impact": "high",
                "confidence": 90,
                "effort": 1,
            },
        },
        headers=ADMIN,
    ).json()
    # Verified artifact edge: link req → a source artifact.
    src = client.post(
        "/v1/artifacts",
        json={"kind": "source", "title": "SRC", "product": "web"},
        headers=ADMIN,
    ).json()
    client.post(
        f"/v1/artifacts/{req['artifact_id']}/links",
        json={
            "kind": "artifact",
            "ref": src["artifact_id"],
            "verify": True,
        },
        headers=ADMIN,
    )
    rel = client.post(
        "/v1/artifacts",
        json={
            "kind": "release",
            "title": "v1",
            "product": "web",
            "links": [{"kind": "artifact", "ref": req["artifact_id"]}],
        },
        headers=ADMIN,
    ).json()

    res = client.get(f"/v1/artifacts/{rel['artifact_id']}/readiness", headers=ADMIN)
    assert res.status_code == 200
    body = res.json()
    assert body["verdict"] == "ready"
    assert body["counts"] == {"ready": 1}
    rq = body["requirements"][0]
    assert rq["artifact_id"] == req["artifact_id"]
    assert rq["verified_links"] == 1
    assert rq["score"] == 90.0  # 50*2*0.9/1

    assert client.get("/v1/artifacts/REL-nope/readiness", headers=ADMIN).status_code == 404


def test_cli_readiness(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    store_path = str(tmp_path / "artifacts.json")

    def _mk(kind: str, title: str, extra: list[str] | None = None) -> str:
        rc = cli_main(
            [
                "artifacts",
                "create",
                "--store",
                store_path,
                "--org-id",
                "acme",
                "--kind",
                kind,
                "--title",
                title,
                "--product",
                "web",
            ]
            + (extra or [])
        )
        assert rc == 0
        return capsys.readouterr().out.split("\t")[0].strip()

    req = _mk("requirement", "REQ-cli")
    src = _mk("source", "SRC-cli")
    assert (
        cli_main(
            [
                "artifacts",
                "link",
                "--store",
                store_path,
                "--org-id",
                "acme",
                "--artifact-id",
                req,
                "--link-kind",
                "artifact",
                "--ref",
                src,
                "--verify",
            ]
        )
        == 0
    )
    capsys.readouterr()
    rel = _mk("release", "v1-cli")
    # Link release → requirement via CLI link.
    assert (
        cli_main(
            [
                "artifacts",
                "link",
                "--store",
                store_path,
                "--org-id",
                "acme",
                "--artifact-id",
                rel,
                "--link-kind",
                "artifact",
                "--ref",
                req,
            ]
        )
        == 0
    )
    capsys.readouterr()

    assert (
        cli_main(
            [
                "artifacts",
                "readiness",
                "--store",
                store_path,
                "--org-id",
                "acme",
                "--artifact-id",
                rel,
            ]
        )
        == 0
    )
    out = capsys.readouterr().out
    assert "ready" in out
    assert req in out

    assert (
        cli_main(
            [
                "artifacts",
                "readiness",
                "--store",
                store_path,
                "--org-id",
                "acme",
                "--artifact-id",
                rel,
                "--json",
            ]
        )
        == 0
    )
    payload = json.loads(capsys.readouterr().out)
    assert payload["verdict"] == "ready"

    assert cli_main(["artifacts", "readiness", "--store", store_path, "--org-id", "acme"]) == 2
