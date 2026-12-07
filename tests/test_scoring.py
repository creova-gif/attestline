"""Priority scoring (M45) — RICE over declared attrs, honest missing handling."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from api.server import create_app
from attestline.artifacts import FileArtifactStore
from attestline.cli import main as cli_main
from attestline.scoring import score_artifact
from attestline.tenancy import OrgRegistry

ADMIN = {"Authorization": "Bearer admintoken"}


def test_rice_happy_path() -> None:
    s = score_artifact(
        "REQ-1",
        {"reach": 500, "impact": "high", "confidence": 80, "effort": 2},
    )
    # 500 * 2.0 * 0.8 / 2 = 400
    assert s.score == 400.0
    assert s.missing == []
    assert s.factors["impact"] == 2.0


def test_named_and_numeric_impact() -> None:
    for raw, want in (
        ("massive", 3.0),
        ("low", 0.5),
        (2, 2.0),
        ("1.5", 1.5),
    ):
        s = score_artifact(
            "R",
            {"reach": 1, "impact": raw, "confidence": 100, "effort": 1},
        )
        assert s.factors["impact"] == want


def test_missing_factors_not_fabricated() -> None:
    s = score_artifact("REQ-2", {"reach": 100})
    assert s.score is None
    assert s.missing == ["impact", "confidence", "effort"]


def test_zero_effort_unscorable() -> None:
    s = score_artifact("R", {"reach": 1, "impact": 1, "confidence": 50, "effort": 0})
    assert s.score is None
    assert "effort>0" in s.missing


def test_confidence_fraction_vs_percent() -> None:
    frac = score_artifact("R", {"reach": 10, "impact": 1, "confidence": 0.5, "effort": 1})
    pct = score_artifact("R", {"reach": 10, "impact": 1, "confidence": 50, "effort": 1})
    assert frac.score == pct.score == 5.0


def test_link_counts_reported_not_folded() -> None:
    s = score_artifact(
        "R",
        {"reach": 1, "impact": 1, "confidence": 1, "effort": 1},
        link_count=3,
        verified_links=2,
    )
    assert s.link_count == 3 and s.verified_links == 2


def test_api_score_and_leaderboard(tmp_path: Path) -> None:
    store = FileArtifactStore(tmp_path / "artifacts.json")
    store.create_artifact(
        "acme",
        "requirement",
        "big",
        product="web",
        attrs={"reach": "1000", "impact": "high", "confidence": "90", "effort": "3"},
        created_by="t",
    )
    small = store.create_artifact(
        "acme",
        "requirement",
        "small",
        product="web",
        attrs={"reach": "10", "impact": "low", "confidence": "50", "effort": "4"},
        created_by="t",
    )
    store.create_artifact("acme", "requirement", "unscored", created_by="t")

    client = TestClient(
        create_app(
            api_token="admintoken",
            org_registry=OrgRegistry(tmp_path / "orgs.json"),
            artifact_store=store,
        )
    )
    one = client.get(f"/v1/artifacts/{small.artifact_id}/score?org_id=acme", headers=ADMIN)
    assert one.status_code == 200
    assert one.json()["score"] == 0.62  # 10 * 0.5 * 0.5 / 4 = 0.625 → 0.62 (round-half-even)

    board = client.get("/v1/artifacts/scores?org_id=acme", headers=ADMIN)
    assert board.status_code == 200
    scores = board.json()["scores"]
    first_scorable = next(s for s in scores if s["score"] is not None)
    assert first_scorable["artifact_id"] != small.artifact_id  # bigger reach ranks first
    assert scores[-1]["score"] is None
    assert scores[-1]["missing"] == [
        "reach",
        "impact",
        "confidence",
        "effort",
    ]

    missing = client.get("/v1/artifacts/NOPE/score?org_id=acme", headers=ADMIN)
    assert missing.status_code == 404


def test_cli_score_and_scores(tmp_path: Path, capsys: Any) -> None:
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
                "R1",
                "--product",
                "web",
                "--attr",
                "reach=100",
                "--attr",
                "impact=high",
                "--attr",
                "confidence=80",
                "--attr",
                "effort=2",
            ]
        )
        == 0
    )
    rid = capsys.readouterr().out.split("\t")[0].strip()

    assert (
        cli_main(
            [
                "artifacts",
                "score",
                "--store",
                store_path,
                "--org-id",
                "acme",
                "--artifact-id",
                rid,
                "--json",
            ]
        )
        == 0
    )
    scored = json.loads(capsys.readouterr().out)
    assert scored["score"] == 80.0

    # Unscorable artifact reports missing factors, exit 0 (not an error —
    # the artifact is real, its factors just aren't declared).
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
                "R2",
            ]
        )
        == 0
    )
    capsys.readouterr()
    assert (
        cli_main(
            [
                "artifacts",
                "scores",
                "--store",
                store_path,
                "--org-id",
                "acme",
                "--kind",
                "requirement",
            ]
        )
        == 0
    )
    out = capsys.readouterr().out
    assert "score=80" in out
    assert "not scorable" in out
