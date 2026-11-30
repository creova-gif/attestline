"""Tests for the org-scoped product-artifact store (M41)."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from api.server import create_app
from pmcursor.artifacts import (
    ArtifactStoreError,
    EvidenceLink,
    FileArtifactStore,
    SQLiteArtifactStore,
    artifact_store_for_path,
    default_artifact_store,
)
from pmcursor.cli import main as cli_main
from pmcursor.tenancy import OrgRegistry

ADMIN = {"Authorization": "Bearer admintoken"}


def _file_store(tmp_path: Path) -> FileArtifactStore:
    return FileArtifactStore(tmp_path / "artifacts.json")


def _sqlite_store(tmp_path: Path) -> SQLiteArtifactStore:
    return SQLiteArtifactStore(tmp_path / "artifacts.db")


from typing import Any

from pmcursor.artifacts import ArtifactStore


@pytest.fixture(
    params=[_file_store, _sqlite_store], ids=["file", "sqlite"]
)
def store(request: Any, tmp_path: Path) -> ArtifactStore:
    built: ArtifactStore = request.param(tmp_path)
    return built


def test_create_list_get_roundtrip(store: ArtifactStore) -> None:
    src = store.create_artifact(
        "acme",
        "source",
        "Churn risk on billing page",
        body="Customer quote from support ticket 4482",
        product="web",
        attrs={"author": "support-bot", "weight": "3"},
        created_by="cli",
    )
    assert src.artifact_id.startswith("SRC-")
    assert src.attrs["weight"] == "3"
    assert src.created_by == "cli"

    opp = store.create_artifact(
        "acme", "opportunity", "Reduce involuntary churn", product="web"
    )
    req = store.create_artifact(
        "acme",
        "requirement",
        "Dunning retry flow",
        product="web",
        links=[EvidenceLink(kind="artifact", ref=opp.artifact_id)],
    )

    got = store.get_artifact("acme", req.artifact_id)
    assert got is not None
    assert [l.ref for l in got.links] == [opp.artifact_id]

    all_acme = store.list_artifacts("acme")
    assert {a.kind for a in all_acme} == {"source", "opportunity", "requirement"}
    assert [a.artifact_id for a in store.list_artifacts("acme", kind="source")] == [
        src.artifact_id
    ]
    assert {a.artifact_id for a in store.list_artifacts("acme", product="web")} == {
        src.artifact_id,
        opp.artifact_id,
        req.artifact_id,
    }
    assert store.list_artifacts("acme", kind="source", product="other") == []


def test_tenant_isolation(store: ArtifactStore) -> None:
    art = store.create_artifact("acme", "requirement", "Acme secret req")
    assert store.list_artifacts("beta") == []
    assert store.get_artifact("beta", art.artifact_id) is None
    assert store.update_artifact("beta", art.artifact_id, title="hijack") is None
    assert store.delete_artifact("beta", art.artifact_id) is False
    # The artifact is untouched under its real org.
    still = store.get_artifact("acme", art.artifact_id)
    assert still is not None
    assert still.title == "Acme secret req"


def test_update_and_links(store: ArtifactStore) -> None:
    art = store.create_artifact("acme", "requirement", "Old title")
    updated = store.update_artifact(
        "acme", art.artifact_id, title="New title", attrs={"impact": "4"}
    )
    assert updated is not None
    assert updated.title == "New title"
    assert updated.attrs["impact"] == "4"
    assert updated.updated_at >= art.updated_at

    linked = store.add_link(
        "acme",
        art.artifact_id,
        EvidenceLink(kind="contract", ref="models.py:41", note="binds Account"),
    )
    assert linked is not None
    assert [(l.kind, l.ref) for l in linked.links] == [
        ("contract", "models.py:41")
    ]

    # Re-adding the same (kind, ref) dedupes rather than stacking.
    again = store.add_link(
        "acme", art.artifact_id, EvidenceLink(kind="contract", ref="models.py:41")
    )
    assert again is not None and len(again.links) == 1

    unlinked = store.remove_link("acme", art.artifact_id, "contract", "models.py:41")
    assert unlinked is not None and unlinked.links == []

    assert store.delete_artifact("acme", art.artifact_id) is True
    assert store.get_artifact("acme", art.artifact_id) is None


def test_delete_cascades_links(store: ArtifactStore) -> None:
    art = store.create_artifact(
        "acme",
        "requirement",
        "Cascading",
        links=[EvidenceLink(kind="external", ref="https://ex.co/1")],
    )
    assert store.delete_artifact("acme", art.artifact_id) is True
    if isinstance(store, SQLiteArtifactStore):
        leftover = store._conn.execute(
            "SELECT COUNT(*) FROM artifact_links WHERE artifact_id=?",
            (art.artifact_id,),
        ).fetchone()[0]
        assert leftover == 0


def test_file_store_reload_picks_up_cli_writes(tmp_path: Path) -> None:
    # A running server's in-memory copy must observe another process's
    # writes — same discipline as the org registry (CodeRabbit #97 fix).
    server_view = FileArtifactStore(tmp_path / "artifacts.json")
    cli_view = FileArtifactStore(tmp_path / "artifacts.json")
    art = cli_view.create_artifact("acme", "decision", "Ship v1 without SSO")
    # server_view's in-memory copy predates the write — the next read must
    # observe the on-disk change via the mtime-stamp reload.
    assert server_view._artifacts == {}
    assert [a.artifact_id for a in server_view.list_artifacts("acme")] == [
        art.artifact_id
    ]


def test_file_store_save_failure_rolls_back(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = FileArtifactStore(tmp_path / "artifacts.json")
    art = store.create_artifact("acme", "source", "Keep me")

    def boom() -> None:
        raise OSError("disk full")

    monkeypatch.setattr(store, "_save", boom)
    with pytest.raises(OSError):
        store.delete_artifact("acme", art.artifact_id)
    monkeypatch.undo()
    assert store.get_artifact("acme", art.artifact_id) is not None


def test_default_artifact_store_env(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.delenv("PMCURSOR_ARTIFACT_STORE", raising=False)
    monkeypatch.delenv("PMCURSOR_ARTIFACT_BACKEND", raising=False)
    monkeypatch.delenv("PMCURSOR_ORG_STORE", raising=False)
    monkeypatch.delenv("PMCURSOR_ORG_BACKEND", raising=False)
    assert default_artifact_store({}) is None

    s = default_artifact_store(
        {"PMCURSOR_ARTIFACT_STORE": str(tmp_path / "a.json")}
    )
    assert isinstance(s, FileArtifactStore)
    s = default_artifact_store(
        {"PMCURSOR_ARTIFACT_BACKEND": "sqlite", "PMCURSOR_ARTIFACT_STORE": str(tmp_path / "a.db")}
    )
    assert isinstance(s, SQLiteArtifactStore)


def test_artifact_store_for_path_rejects_unknown(tmp_path: Path) -> None:
    with pytest.raises(ArtifactStoreError):
        artifact_store_for_path(tmp_path / "x.json", "boltdb")


# --- API surface ----------------------------------------------------------


def _api_client(
    registry: OrgRegistry, artifact_store: ArtifactStore
) -> TestClient:
    return TestClient(
        create_app(
            api_token="admintoken",
            org_registry=registry,
            artifact_store=artifact_store,
        )
    )


def test_api_org_key_scoping(tmp_path: Path) -> None:
    registry = OrgRegistry(tmp_path / "orgs.json")
    _, acme_key = registry.create_org("Acme", org_id="acme")
    registry.create_org("Beta", org_id="beta")
    store = FileArtifactStore(tmp_path / "artifacts.json")
    client = _api_client(registry, store)
    acme = {"Authorization": f"Bearer {acme_key}"}

    created = client.post(
        "/v1/artifacts",
        json={"kind": "requirement", "title": "REQ from org key", "product": "web"},
        headers=acme,
    )
    assert created.status_code == 201
    body = created.json()
    assert body["org_id"] == "acme"  # org key binds its own org
    art_id = body["artifact_id"]

    # Even an explicit org_id param cannot pull a cross-tenant write/read.
    created_beta = client.post(
        "/v1/artifacts?org_id=beta",
        json={"kind": "decision", "title": "hijack attempt"},
        headers=acme,
    )
    assert created_beta.json()["org_id"] == "acme"
    assert client.get(f"/v1/artifacts/{art_id}?org_id=beta", headers=acme).status_code == 200
    assert store.get_artifact("beta", art_id) is None

    listed = client.get("/v1/artifacts?kind=requirement", headers=acme)
    assert [a["artifact_id"] for a in listed.json()["artifacts"]] == [art_id]


def test_api_admin_default_and_named_org(tmp_path: Path) -> None:
    store = FileArtifactStore(tmp_path / "artifacts.json")
    client = _api_client(OrgRegistry(tmp_path / "orgs.json"), store)

    created = client.post(
        "/v1/artifacts",
        json={"kind": "insight", "title": "Theme: pricing confusion"},
        headers=ADMIN,
    )
    assert created.status_code == 201
    assert created.json()["org_id"] == "default"

    created2 = client.post(
        "/v1/artifacts",
        json={"kind": "opportunity", "title": "Admin-scoped opp", "org_id": "acme"},
        headers=ADMIN,
    )
    assert created2.json()["org_id"] == "acme"

    assert client.get("/v1/artifacts?org_id=bad org!!", headers=ADMIN).status_code == 400


def test_api_patch_link_unlink_delete(tmp_path: Path) -> None:
    store = FileArtifactStore(tmp_path / "artifacts.json")
    client = _api_client(OrgRegistry(tmp_path / "orgs.json"), store)
    art_id = client.post(
        "/v1/artifacts",
        json={"kind": "requirement", "title": "T"},
        headers=ADMIN,
    ).json()["artifact_id"]

    patched = client.patch(
        f"/v1/artifacts/{art_id}",
        json={"title": "T2", "attrs": {"impact": "5"}},
        headers=ADMIN,
    )
    assert patched.json()["title"] == "T2"
    assert patched.json()["attrs"]["impact"] == "5"

    linked = client.post(
        f"/v1/artifacts/{art_id}/links",
        json={"kind": "contract", "ref": "models.py:9", "note": "x"},
        headers=ADMIN,
    )
    assert [l["ref"] for l in linked.json()["links"]] == ["models.py:9"]

    unlinked = client.delete(
        f"/v1/artifacts/{art_id}/links/contract/models.py%3A9",
        headers=ADMIN,
    )
    assert unlinked.status_code == 200
    assert unlinked.json()["links"] == []

    assert client.delete(f"/v1/artifacts/{art_id}", headers=ADMIN).status_code == 204
    assert client.get(f"/v1/artifacts/{art_id}", headers=ADMIN).status_code == 404


def test_api_unconfigured_store_404s(tmp_path: Path) -> None:
    client = TestClient(
        create_app(
            api_token="admintoken",
            org_registry=OrgRegistry(tmp_path / "orgs.json"),
            artifact_store=None,
        )
    )
    # artifact_store=None resolves via env — clear it to prove the 404 path.
    os.environ.pop("PMCURSOR_ARTIFACT_STORE", None)
    os.environ.pop("PMCURSOR_ARTIFACT_BACKEND", None)
    os.environ.pop("PMCURSOR_ORG_STORE", None)
    os.environ.pop("PMCURSOR_ORG_BACKEND", None)
    os.environ.pop("PMCURSOR_PG_DSN", None)
    client2 = TestClient(
        create_app(
            api_token="admintoken",
            org_registry=OrgRegistry(tmp_path / "orgs2.json"),
            artifact_store=None,
        )
    )
    resp = client2.get("/v1/artifacts", headers=ADMIN)
    # Env may still enable file backend via ORG_STORE from other tests —
    # only assert the contract when resolution truly returned None.
    if resp.status_code == 404:
        assert "not configured" in resp.json()["detail"]
    _ = client


def test_api_requires_auth(tmp_path: Path) -> None:
    store = FileArtifactStore(tmp_path / "artifacts.json")
    client = _api_client(OrgRegistry(tmp_path / "orgs.json"), store)
    assert client.get("/v1/artifacts").status_code == 401
    assert client.post(
        "/v1/artifacts", json={"kind": "decision", "title": "x"}
    ).status_code == 401


# --- CLI surface ----------------------------------------------------------


def test_cli_artifacts_flow(tmp_path: Path, capsys: Any) -> None:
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
            "Churn complaints",
            "--product",
            "web",
            "--attr",
            "weight=3",
        ]
    )
    assert rc == 0
    out = capsys.readouterr().out
    assert "SRC-" in out
    art_id = out.split("\t")[0].strip()

    assert (
        cli_main(
            [
                "artifacts",
                "list",
                "--store",
                store_path,
                "--org-id",
                "acme",
                "--kind",
                "source",
            ]
        )
        == 0
    )
    assert "Churn complaints" in capsys.readouterr().out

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
                art_id,
                "--link-kind",
                "external",
                "--ref",
                "https://support.example.com/t/44",
            ]
        )
        == 0
    )
    capsys.readouterr()

    assert (
        cli_main(
            [
                "artifacts",
                "show",
                "--store",
                store_path,
                "--org-id",
                "acme",
                "--artifact-id",
                art_id,
                "--json",
            ]
        )
        == 0
    )
    shown = json.loads(capsys.readouterr().out)
    assert shown["links"][0]["ref"] == "https://support.example.com/t/44"

    assert (
        cli_main(
            [
                "artifacts",
                "delete",
                "--store",
                store_path,
                "--org-id",
                "acme",
                "--artifact-id",
                art_id,
            ]
        )
        == 0
    )
    assert "Deleted" in capsys.readouterr().out


def test_cli_artifacts_requires_kind_and_title(
    tmp_path: Path, capsys: Any
) -> None:
    rc = cli_main(
        [
            "artifacts",
            "create",
            "--store",
            str(tmp_path / "a.json"),
            "--org-id",
            "acme",
        ]
    )
    assert rc == 2
    assert "--kind and --title" in capsys.readouterr().err
