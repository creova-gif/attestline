"""Tests for experiment binding reports (M48)."""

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
    FileArtifactStore,
    SQLiteArtifactStore,
)
from attestline.cli import main as cli_main
from attestline.experiments import compute_experiment
from attestline.models import RepoMap, TelemetryContract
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


def _repo(tmp_path: Path) -> tuple[Path, RepoMap]:
    root = tmp_path / "repo"
    root.mkdir()
    (root / "flags.py").write_text(
        "from flags import is_flag_enabled\n"
        'if is_flag_enabled("new_checkout"):\n'
        "    track_event('checkout_completed')\n",
        encoding="utf-8",
    )
    rmap = RepoMap(
        repo_root=str(root),
        indexed_files=["flags.py"],
        telemetry=[
            TelemetryContract(
                event_name="checkout_completed",
                source_kind="track_event",
                file_path="flags.py",
                line=3,
            )
        ],
    )
    return root, rmap


def _exp(store: ArtifactStore, **attrs: Any) -> Artifact:
    return store.create_artifact(
        "acme",
        "experiment",
        "checkout test",
        product="web",
        attrs=attrs,
        created_by="t",
    )


def test_unbound_no_declarations(store: ArtifactStore) -> None:
    art = _exp(store)
    report = compute_experiment(art)
    assert report.status == "unbound"
    assert "no flag_key" in report.detail


def test_unknown_without_repo_root(store: ArtifactStore) -> None:
    art = _exp(store, flag_key="new_checkout", metrics=["checkout_completed"])
    report = compute_experiment(art)
    assert report.status == "unknown"
    assert "repo_root" in report.detail


def test_bound(store: ArtifactStore, tmp_path: Path) -> None:
    root, rmap = _repo(tmp_path)
    art = _exp(
        store,
        flag_key="new_checkout",
        metrics=["checkout_completed"],
    )
    report = compute_experiment(art, repo_map=rmap, repo_root=root)
    assert report.status == "bound"
    assert report.flag_sites == ["flags.py:2"]
    assert report.metrics_indexed == ["checkout_completed"]
    assert report.metrics_missing == []


def test_partial_missing_metric(store: ArtifactStore, tmp_path: Path) -> None:
    root, rmap = _repo(tmp_path)
    art = _exp(
        store,
        flag_key="new_checkout",
        metrics=["checkout_completed", "never_instrumented"],
    )
    report = compute_experiment(art, repo_map=rmap, repo_root=root)
    assert report.status == "partial"
    assert report.metrics_missing == ["never_instrumented"]
    assert "never_instrumented" in report.detail


def test_unbound_flag_absent(store: ArtifactStore, tmp_path: Path) -> None:
    root, rmap = _repo(tmp_path)
    art = _exp(store, flag_key="ghost_flag", primary_metric="checkout_completed")
    report = compute_experiment(art, repo_map=rmap, repo_root=root)
    assert report.status == "unbound"
    assert "ghost_flag" in report.detail
    assert "ungated" in report.detail
    # primary_metric shorthand parsed into metrics.
    assert report.metrics == ["checkout_completed"]
    assert report.metrics_indexed == ["checkout_completed"]


def test_metrics_without_flag_is_unbound(store: ArtifactStore, tmp_path: Path) -> None:
    root, rmap = _repo(tmp_path)
    art = _exp(store, metrics="checkout_completed")
    report = compute_experiment(art, repo_map=rmap, repo_root=root)
    # No flag_key declared and no call site → no rollout gate.
    assert report.status == "unbound"
    assert "ungated" in report.detail


def _api_client(registry: OrgRegistry, artifact_store: ArtifactStore) -> TestClient:
    return TestClient(
        create_app(
            api_token="admintoken",
            org_registry=registry,
            artifact_store=artifact_store,
        )
    )


def test_api_experiment_endpoint(tmp_path: Path) -> None:
    registry = OrgRegistry(tmp_path / "orgs.json")
    registry.create_org("Acme", org_id="acme")
    registry.add_workspace_root("acme", str(tmp_path))
    store = FileArtifactStore(tmp_path / "artifacts.json")
    client = _api_client(registry, store)
    root, _ = _repo(tmp_path)

    art = client.post(
        "/v1/artifacts",
        json={
            "kind": "experiment",
            "title": "EXP",
            "product": "web",
            "org_id": "acme",
            "attrs": {
                "flag_key": "new_checkout",
                "metrics": ["checkout_completed"],
            },
        },
        headers=ADMIN,
    ).json()

    res = client.get(
        f"/v1/artifacts/{art['artifact_id']}/experiment?repo_root={root}&org_id=acme",
        headers=ADMIN,
    )
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "bound"
    assert body["flag_sites"] == ["flags.py:2"]

    # No repo_root → unknown, never assumed.
    res2 = client.get(
        f"/v1/artifacts/{art['artifact_id']}/experiment?org_id=acme",
        headers=ADMIN,
    )
    assert res2.json()["status"] == "unknown"

    assert client.get("/v1/artifacts/EXP-nope/experiment", headers=ADMIN).status_code == 404


def test_cli_experiment(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    store_path = str(tmp_path / "artifacts.json")
    root, _ = _repo(tmp_path)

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
                "experiment",
                "--title",
                "EXP-cli",
                "--product",
                "web",
                "--attr",
                "flag_key=new_checkout",
                "--attr",
                "metrics=checkout_completed",
            ]
        )
        == 0
    )
    art_id = capsys.readouterr().out.split("\t")[0].strip()

    assert (
        cli_main(
            [
                "artifacts",
                "experiment",
                "--store",
                store_path,
                "--org-id",
                "acme",
                "--artifact-id",
                art_id,
                "--repo-root",
                str(root),
            ]
        )
        == 0
    )
    out = capsys.readouterr().out
    assert "bound" in out
    assert "flags.py:2" in out
    assert "checkout_completed" in out

    assert (
        cli_main(
            [
                "artifacts",
                "experiment",
                "--store",
                store_path,
                "--org-id",
                "acme",
                "--artifact-id",
                art_id,
                "--repo-root",
                str(root),
                "--json",
            ]
        )
        == 0
    )
    payload = json.loads(capsys.readouterr().out)
    assert payload["status"] == "bound"

    assert cli_main(["artifacts", "experiment", "--store", store_path, "--org-id", "acme"]) == 2
