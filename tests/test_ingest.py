"""Feedback ingest (M44) — parse_feedback + /v1/artifacts/ingest + CLI."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from api.server import create_app
from pmcursor.artifacts import ArtifactStore, FileArtifactStore
from pmcursor.cli import main as cli_main
from pmcursor.ingest import IngestError, format_for_filename, parse_feedback
from pmcursor.tenancy import OrgRegistry

ADMIN = {"Authorization": "Bearer admintoken"}


def _api_client(store: ArtifactStore) -> TestClient:
    return TestClient(
        create_app(
            api_token="admintoken",
            org_registry=OrgRegistry(Path("/nonexistent/orgs.json")),
            artifact_store=store,
        )
    )


# --- parser ---------------------------------------------------------------


def test_format_for_filename() -> None:
    assert format_for_filename("feedback.md") == "markdown"
    assert format_for_filename("notes.txt") == "text"
    assert format_for_filename("export.json") == "json"
    assert format_for_filename("survey.csv") == "csv"
    assert format_for_filename("README") is None


def test_markdown_bullets_and_sections() -> None:
    items = parse_feedback(
        "# Onboarding\n- first run is confusing\n* docs are stale\n\n"
        "## Pricing\n1. want annual billing\n",
        "markdown",
    )
    assert [i["title"] for i in items] == [
        "first run is confusing",
        "docs are stale",
        "want annual billing",
    ]
    assert items[0]["attrs"]["section"] == "Onboarding"
    assert items[2]["attrs"]["section"] == "Pricing"


def test_text_lines() -> None:
    items = parse_feedback("app crashes on export\n\nslow dashboards\n", "text")
    assert len(items) == 2
    assert items[1]["title"] == "slow dashboards"


def test_json_variants() -> None:
    assert len(parse_feedback('["a", "b"]', "json")) == 2
    items = parse_feedback(
        '[{"title": "x", "body": "detail", "channel": "zendesk"}]', "json"
    )
    assert items[0]["attrs"]["channel"] == "zendesk"
    items2 = parse_feedback('{"feedback": [{"text": "y"}]}', "json")
    assert items2[0]["title"] == "y"
    with pytest.raises(IngestError, match="invalid JSON"):
        parse_feedback("{not json", "json")
    with pytest.raises(IngestError, match="list"):
        parse_feedback('{"nope": 1}', "json")


def test_csv_rows() -> None:
    items = parse_feedback(
        "title,body,channel\nexport crash,500 error on zip,zendesk\n"
        "dark mode,,twitter\n",
        "csv",
    )
    assert items[0]["title"] == "export crash"
    assert items[0]["body"] == "500 error on zip"
    assert items[0]["attrs"]["channel"] == "zendesk"
    assert items[1]["attrs"]["channel"] == "twitter"
    assert items[1]["body"] == ""
    with pytest.raises(IngestError, match="title"):
        parse_feedback("a,b\n1,2\n", "csv")


def test_empty_file_errors() -> None:
    with pytest.raises(IngestError, match="no feedback items"):
        parse_feedback("# Only a heading\n", "markdown")


# --- API ------------------------------------------------------------------


def test_api_ingest_creates_sources(tmp_path: Path) -> None:
    store = FileArtifactStore(tmp_path / "artifacts.json")
    client = _api_client(store)
    resp = client.post(
        "/v1/artifacts/ingest",
        json={
            "format": "markdown",
            "content": "- export crashes\n- want dark mode\n",
            "product": "web",
        },
        headers=ADMIN,
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["created"] == 2
    art = body["artifacts"][0]
    assert art["kind"] == "source"
    assert art["product"] == "web"
    assert art["attrs"]["ingest_format"] == "markdown"
    assert art["created_by"] == "ingest"
    assert store.get_artifact("default", art["artifact_id"]) is not None

    bad = client.post(
        "/v1/artifacts/ingest",
        json={"format": "json", "content": "{nope"},
        headers=ADMIN,
    )
    assert bad.status_code == 422


def test_api_ingest_org_key_scoping(tmp_path: Path) -> None:
    registry = OrgRegistry(tmp_path / "orgs.json")
    _, acme_key = registry.create_org("Acme", org_id="acme")
    store = FileArtifactStore(tmp_path / "artifacts.json")
    client = TestClient(
        create_app(
            api_token="admintoken",
            org_registry=registry,
            artifact_store=store,
        )
    )
    resp = client.post(
        "/v1/artifacts/ingest",
        json={
            "format": "text",
            "content": "key-scoped feedback\n",
            "org_id": "beta",  # org keys cannot cross tenants
        },
        headers={"Authorization": f"Bearer {acme_key}"},
    )
    assert resp.status_code == 201
    assert resp.json()["artifacts"][0]["org_id"] == "acme"


# --- CLI ------------------------------------------------------------------


def test_cli_ingest(tmp_path: Path, capsys: Any) -> None:
    store_path = str(tmp_path / "artifacts.json")
    fb = tmp_path / "feedback.md"
    fb.write_text("# Bugs\n- export crashes\n- signup loops\n", encoding="utf-8")

    rc = cli_main(
        [
            "artifacts",
            "ingest",
            "--store",
            store_path,
            "--org-id",
            "acme",
            "--file",
            str(fb),
            "--product",
            "web",
            "--json",
        ]
    )
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["created"] == 2
    assert len(out["artifact_ids"]) == 2

    rc = cli_main(
        [
            "artifacts",
            "list",
            "--store",
            store_path,
            "--org-id",
            "acme",
            "--kind",
            "source",
            "--json",
        ]
    )
    assert rc == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["artifacts"]) == 2
    assert listed["artifacts"][0]["attrs"]["ingested_from"] == "feedback.md"


def test_cli_ingest_failures(tmp_path: Path, capsys: Any) -> None:
    store_path = str(tmp_path / "artifacts.json")
    assert (
        cli_main(
            [
                "artifacts",
                "ingest",
                "--store",
                store_path,
                "--file",
                str(tmp_path / "nope.md"),
            ]
        )
        == 2
    )
    odd = tmp_path / "feedback.xyz"
    odd.write_text("hi\n", encoding="utf-8")
    assert (
        cli_main(
            ["artifacts", "ingest", "--store", store_path, "--file", str(odd)]
        )
        == 2
    )
    assert "cannot infer format" in capsys.readouterr().err
