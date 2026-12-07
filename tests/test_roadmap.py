"""Tests for the roadmap view (M53)."""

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
from attestline.roadmap import compute_roadmap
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
    product: str = "web",
    attrs: dict[str, Any] | None = None,
    links: list[EvidenceLink] | None = None,
) -> Artifact:
    return store.create_artifact(
        org,
        kind,  # type: ignore[arg-type]
        title,
        product=product,
        attrs=attrs or {},
        links=links or [],
        created_by="t",
    )


def test_empty_roadmap(store: ArtifactStore) -> None:
    view = compute_roadmap(store, "acme")
    assert view.org_id == "acme"
    assert view.items == []
    assert view.counts == {}


def test_horizon_grouping_and_sort(store: ArtifactStore) -> None:
    _mk(store, "acme", "roadmap_item", "later-item", attrs={"horizon": "later"})
    _mk(store, "acme", "roadmap_item", "now-item", attrs={"horizon": "now"})
    _mk(store, "acme", "roadmap_item", "no-horizon")
    _mk(store, "acme", "roadmap_item", "next-item", attrs={"horizon": "next"})
    # Unknown horizon values report unscheduled, never guessed.
    _mk(store, "acme", "roadmap_item", "weird", attrs={"horizon": "q3-2026"})

    view = compute_roadmap(store, "acme")
    assert [i.title for i in view.items] == [
        "now-item",
        "next-item",
        "later-item",
        "no-horizon",
        "weird",
    ]
    assert view.counts == {
        "now": 1,
        "next": 1,
        "later": 1,
        "unscheduled": 2,
    }
    by_title = {i.title: i for i in view.items}
    assert by_title["weird"].horizon == "unscheduled"
    assert by_title["no-horizon"].horizon == "unscheduled"


def test_release_and_requirement_binding(store: ArtifactStore) -> None:
    req = _mk(store, "acme", "requirement", "REQ-alpha")
    req2 = _mk(store, "acme", "requirement", "REQ-beta")
    src = _mk(store, "acme", "source", "SRC-1")
    rel = _mk(store, "acme", "release", "v2.0")
    item = _mk(
        store,
        "acme",
        "roadmap_item",
        "Ship alpha",
        attrs={"horizon": "now"},
        links=[
            EvidenceLink(kind="artifact", ref=req.artifact_id, verified_at=STAMP),
            EvidenceLink(kind="artifact", ref=req2.artifact_id),
            EvidenceLink(kind="artifact", ref=rel.artifact_id),
            EvidenceLink(kind="artifact", ref=src.artifact_id),
        ],
    )

    view = compute_roadmap(store, "acme")
    assert len(view.items) == 1
    it = view.items[0]
    assert it.artifact_id == item.artifact_id
    assert it.horizon == "now"
    assert it.release_id == rel.artifact_id
    assert it.release_title == "v2.0"
    # Only requirement-kind targets appear; sources are ignored.
    assert [r.artifact_id for r in it.requirements] == [
        req.artifact_id,
        req2.artifact_id,
    ]
    assert it.link_count == 4
    assert it.verified_links == 1


def test_score_and_missing_factors(store: ArtifactStore) -> None:
    scored = _mk(
        store,
        "acme",
        "roadmap_item",
        "scored",
        attrs={
            "horizon": "next",
            "reach": 100,
            "impact": "high",
            "confidence": 80,
            "effort": 2,
        },
    )
    _mk(store, "acme", "roadmap_item", "unscored", attrs={"horizon": "next", "reach": 5})

    view = compute_roadmap(store, "acme")
    by_title = {i.title: i for i in view.items}
    # 100 * 2 * 0.8 / 2 = 80.0; higher score sorts first within horizon.
    assert by_title["scored"].score == 80.0
    assert by_title["scored"].missing_factors == []
    assert by_title["unscored"].score is None
    assert "impact" in by_title["unscored"].missing_factors
    assert view.items[0].artifact_id == scored.artifact_id


def test_org_and_product_isolation(store: ArtifactStore) -> None:
    _mk(store, "acme", "roadmap_item", "acme-now", attrs={"horizon": "now"})
    _mk(store, "acme", "roadmap_item", "acme-mobile", product="mobile", attrs={"horizon": "now"})
    _mk(store, "other", "roadmap_item", "other-now", attrs={"horizon": "now"})

    all_acme = compute_roadmap(store, "acme")
    assert {i.title for i in all_acme.items} == {
        "acme-now",
        "acme-mobile",
    }
    web_only = compute_roadmap(store, "acme", product="web")
    assert [i.title for i in web_only.items] == ["acme-now"]
    assert compute_roadmap(store, "other").items[0].title == "other-now"


def test_dangling_links_ignored(store: ArtifactStore) -> None:
    item = _mk(
        store,
        "acme",
        "roadmap_item",
        "dangling",
        attrs={"horizon": "now"},
        links=[
            EvidenceLink(kind="artifact", ref="ART-missing-1"),
            EvidenceLink(kind="artifact", ref="ART-missing-2"),
        ],
    )
    view = compute_roadmap(store, "acme")
    it = view.items[0]
    assert it.artifact_id == item.artifact_id
    assert it.requirements == []
    assert it.release_id is None
    assert it.link_count == 2


def test_api_roadmap_endpoint(tmp_path: Path) -> None:
    store = FileArtifactStore(tmp_path / "artifacts.json")
    client = TestClient(
        create_app(
            api_token="admintoken",
            org_registry=OrgRegistry(tmp_path / "orgs.json"),
            artifact_store=store,
        )
    )

    req = client.post(
        "/v1/artifacts",
        json={
            "kind": "requirement",
            "title": "REQ-api",
            "product": "web",
        },
        headers=ADMIN,
    ).json()
    item = client.post(
        "/v1/artifacts",
        json={
            "kind": "roadmap_item",
            "title": "API item",
            "product": "web",
            "attrs": {"horizon": "now"},
            "links": [{"kind": "artifact", "ref": req["artifact_id"]}],
        },
        headers=ADMIN,
    ).json()

    res = client.get("/v1/roadmap", headers=ADMIN)
    assert res.status_code == 200
    body = res.json()
    assert body["org_id"] == "default"
    assert body["counts"] == {"now": 1}
    assert body["items"][0]["artifact_id"] == item["artifact_id"]
    assert body["items"][0]["requirements"][0]["artifact_id"] == (req["artifact_id"])

    # Product filter narrows the view.
    res2 = client.get("/v1/roadmap?product=mobile", headers=ADMIN)
    assert res2.status_code == 200
    assert res2.json()["items"] == []


def test_cli_roadmap(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    store_path = str(tmp_path / "artifacts.json")

    def _mk_cli(kind: str, title: str, *extra: str) -> str:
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
            + list(extra)
        )
        assert rc == 0
        return capsys.readouterr().out.split("\t")[0].strip()

    req = _mk_cli("requirement", "REQ-cli")
    item = _mk_cli(
        "roadmap_item",
        "CLI item",
        "--attr",
        "horizon=next",
    )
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
                item,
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
                "roadmap",
                "--store",
                store_path,
                "--org-id",
                "acme",
                "--json",
            ]
        )
        == 0
    )
    view = json.loads(capsys.readouterr().out)
    assert view["org_id"] == "acme"
    assert view["counts"] == {"next": 1}
    assert view["items"][0]["artifact_id"] == item
    assert view["items"][0]["requirements"][0]["artifact_id"] == req

    # Text mode renders horizon + evidence counts.
    assert (
        cli_main(
            [
                "roadmap",
                "--store",
                store_path,
                "--org-id",
                "acme",
            ]
        )
        == 0
    )
    out = capsys.readouterr().out
    assert "[next]" in out
    assert "verified=0/1" in out
    assert "REQ-cli" in out
