"""Tests for AI PRD binding drafts (M49)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from api.server import create_app
from attestline.artifacts import (
    ArtifactStore,
    EvidenceLink,
    FileArtifactStore,
    SQLiteArtifactStore,
)
from attestline.cli import main as cli_main
from attestline.prd import draft_prd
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


def _seed(store: ArtifactStore) -> None:
    src = store.create_artifact("acme", "source", "churn feedback", product="web", created_by="t")
    req = store.create_artifact(
        "acme",
        "requirement",
        "REQ billing",
        product="web",
        attrs={"reach": 500, "impact": "high"},
        links=[EvidenceLink(kind="artifact", ref=src.artifact_id, verified_at=STAMP)],
        created_by="t",
    )
    store.create_artifact(
        "acme",
        "release",
        "v2.0",
        product="web",
        links=[EvidenceLink(kind="artifact", ref=req.artifact_id)],
        created_by="t",
    )
    store.create_artifact("acme", "decision", "use stripe", product="mobile", created_by="t")


def test_draft_sections_and_evidence(store: ArtifactStore) -> None:
    _seed(store)
    draft = draft_prd(store, "acme", product="web")
    assert draft.method == "deterministic"
    assert draft.artifact_count == 3
    assert draft.verified_link_count == 1
    assert draft.sections["requirement"] == 1
    assert draft.sections["release"] == 1
    assert "REQ billing" in draft.markdown
    assert "(verified)" in draft.markdown
    assert "(inferred)" in draft.markdown
    # mobile product artifact excluded by filter.
    assert "use stripe" not in draft.markdown


def test_draft_empty_store(store: ArtifactStore) -> None:
    draft = draft_prd(store, "acme")
    assert draft.artifact_count == 0
    assert draft.markdown.startswith("# PRD Draft")


class _FakeLLM:
    def generate(self, *, system: str, prompt: str, max_tokens: int) -> str:
        return "Two requirements ship this quarter."


class _FailingLLM:
    def generate(self, *, system: str, prompt: str, max_tokens: int) -> str:
        raise RuntimeError("backend down")


def test_llm_summary_method(store: ArtifactStore) -> None:
    _seed(store)
    draft = draft_prd(store, "acme", product="web", llm_client=_FakeLLM())
    assert draft.method == "claude"
    assert "Executive summary" in draft.markdown
    assert "Two requirements" in draft.markdown
    # Sections still deterministic.
    assert "REQ billing" in draft.markdown


def test_llm_failure_falls_back(store: ArtifactStore) -> None:
    _seed(store)
    draft = draft_prd(store, "acme", product="web", llm_client=_FailingLLM())
    assert draft.method == "deterministic"
    assert "REQ billing" in draft.markdown


def _api_client(registry: OrgRegistry, artifact_store: ArtifactStore) -> TestClient:
    return TestClient(
        create_app(
            api_token="admintoken",
            org_registry=registry,
            artifact_store=artifact_store,
        )
    )


def test_api_prd_draft(tmp_path: Path) -> None:
    store = FileArtifactStore(tmp_path / "artifacts.json")
    client = _api_client(OrgRegistry(tmp_path / "orgs.json"), store)
    _seed(store)

    res = client.get("/v1/prd/draft?product=web&org_id=acme", headers=ADMIN)
    assert res.status_code == 200
    body = res.json()
    assert body["method"] == "deterministic"
    assert body["artifact_count"] == 3
    assert "REQ billing" in body["markdown"]

    res_all = client.get("/v1/prd/draft?org_id=acme", headers=ADMIN)
    assert res_all.json()["artifact_count"] == 4


def test_cli_prd_draft(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    store_path = str(tmp_path / "artifacts.json")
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
                "requirement",
                "--title",
                "REQ-cli",
                "--product",
                "web",
            ]
        )
        == 0
    )
    capsys.readouterr()

    assert (
        cli_main(
            [
                "prd",
                "draft",
                "--store",
                store_path,
                "--org-id",
                "acme",
                "--product",
                "web",
            ]
        )
        == 0
    )
    out = capsys.readouterr().out
    assert "# PRD Draft — web" in out
    assert "REQ-cli" in out

    out_file = tmp_path / "PRD.md"
    assert (
        cli_main(
            [
                "prd",
                "draft",
                "--store",
                store_path,
                "--org-id",
                "acme",
                "--out",
                str(out_file),
            ]
        )
        == 0
    )
    capsys.readouterr()
    assert "REQ-cli" in out_file.read_text(encoding="utf-8")

    assert (
        cli_main(
            [
                "prd",
                "draft",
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
    assert payload["artifact_count"] == 1
    assert payload["method"] == "deterministic"
