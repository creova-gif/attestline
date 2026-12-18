"""Tests for the demo workspace seed (M55)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from attestline.artifacts import (
    ArtifactStore,
    FileArtifactStore,
    SQLiteArtifactStore,
)
from attestline.cli import main as cli_main
from attestline.demo import seed_demo_workspace
from attestline.models import RepoMap, TelemetryContract


def _file_store(tmp_path: Path) -> FileArtifactStore:
    return FileArtifactStore(tmp_path / "artifacts.json")


def _sqlite_store(tmp_path: Path) -> SQLiteArtifactStore:
    return SQLiteArtifactStore(tmp_path / "artifacts.db")


@pytest.fixture(params=[_file_store, _sqlite_store], ids=["file", "sqlite"])
def store(request: Any, tmp_path: Path) -> ArtifactStore:
    built: ArtifactStore = request.param(tmp_path)
    return built


def _repo_map() -> RepoMap:
    return RepoMap(
        repo_root=".",
        indexed_files=["src/app.py", "README.md"],
        telemetry=[
            TelemetryContract(
                event_name="invite_completed",
                source_kind="track_event",
                file_path="src/app.py",
                line=10,
            )
        ],
    )


def test_seed_creates_full_chain(store: ArtifactStore) -> None:
    report = seed_demo_workspace(store, "demo")
    assert not report.already_seeded
    assert set(report.created) == {
        "source_feedback",
        "source_ticket",
        "insight",
        "opportunity",
        "requirement",
        "roadmap_item",
        "release",
        "experiment",
        "decision",
    }
    # Artifact-kind links verified for real (targets exist).
    assert report.verified_links >= 5
    onboarding = report.onboarding
    assert onboarding is not None
    # Everything except the Keelway handoff completes honestly.
    assert onboarding.complete == 8
    assert onboarding.next_step == "handed_off"

    req = store.get_artifact("demo", report.created["requirement"])
    assert req is not None
    assert req.attrs["demo_seed"] is True
    assert req.attrs["reach"] == 500
    assert any(link.verified_at for link in req.links)


def test_seed_is_idempotent(store: ArtifactStore) -> None:
    first = seed_demo_workspace(store, "demo")
    second = seed_demo_workspace(store, "demo")
    assert second.already_seeded
    assert second.created == {}
    assert len(store.list_artifacts("demo")) == len(store.list_artifacts("demo"))
    assert len(store.list_artifacts("demo")) == len(first.created)


def test_repo_root_adds_verified_contract_and_telemetry(
    store: ArtifactStore, tmp_path: Path
) -> None:
    root = tmp_path / "repo"
    root.mkdir()
    (root / "app.py").write_text("x = 1\n")
    rm = RepoMap(
        repo_root=str(root),
        indexed_files=["app.py"],
        telemetry=[
            TelemetryContract(
                event_name="signup_done",
                source_kind="track_event",
                file_path="app.py",
                line=1,
            )
        ],
    )
    report = seed_demo_workspace(store, "demo", repo_map=rm, repo_root=root)
    req = store.get_artifact("demo", report.created["requirement"])
    assert req is not None
    kinds = {(l.kind, l.ref) for l in req.links}
    assert ("contract", "app.py:1") in kinds
    assert ("telemetry", "signup_done") in kinds
    contract = next(l for l in req.links if l.kind == "contract")
    telemetry = next(l for l in req.links if l.kind == "telemetry")
    assert contract.verified_at
    assert telemetry.verified_at


def test_orgs_are_isolated(store: ArtifactStore) -> None:
    seed_demo_workspace(store, "demo")
    assert store.list_artifacts("other") == []
    other = seed_demo_workspace(store, "other")
    assert not other.already_seeded
    assert len(store.list_artifacts("other")) == 9


def test_cli_demo(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    store_path = str(tmp_path / "artifacts.json")
    org_store = tmp_path / "orgs.json"
    monkeypatch.setenv("ATTESTLINE_ORG_STORE", str(org_store))
    assert cli_main(["demo", "--store", store_path, "--org-id", "demo"]) == 0
    out = capsys.readouterr().out
    assert "seeded 9 artifacts" in out
    assert "verified_links=" in out
    assert "onboarding: 8/9" in out
    assert "next: handed_off" in out
    assert "org demo" in out and "registered" in out
    assert "alk_" in out

    # Idempotent second run.
    assert cli_main(["demo", "--store", store_path, "--org-id", "demo"]) == 0
    second = capsys.readouterr().out
    assert "already seeded" in second
    assert "registered" not in second

    # JSON mode.
    assert (
        cli_main(
            [
                "demo",
                "--store",
                store_path,
                "--org-id",
                "demo",
                "--json",
            ]
        )
        == 0
    )
    report = json.loads(capsys.readouterr().out)
    assert report["already_seeded"] is True
    assert report["org_registered"] is False
    assert report["onboarding"]["complete"] == 8


def test_cli_demo_bad_repo_root(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    store_path = str(tmp_path / "artifacts.json")
    rc = cli_main(
        [
            "demo",
            "--store",
            store_path,
            "--repo-root",
            "/nonexistent-path-xyz",
        ]
    )
    assert rc == 2
    assert "not a directory" in capsys.readouterr().err
