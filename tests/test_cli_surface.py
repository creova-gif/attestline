"""Coverage for CLI handlers that run offline: github-app manifest,
dashboard, and federate."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from attestline.cli import main


def _build_repo(root: Path) -> Path:
    repo = root / "repo"
    (repo / "src").mkdir(parents=True)
    (repo / "src" / "schemas.py").write_text(
        "from pydantic import BaseModel\n\nclass Widget(BaseModel):\n    widget_id: str\n",
        encoding="utf-8",
    )
    return repo


def test_github_app_manifest_outputs_manifest(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    rc = main(
        [
            "github-app",
            "manifest",
            "--name",
            "attestline-ci",
            "--webhook-url",
            "https://pm.example.com/v1/webhooks/github",
        ]
    )
    assert rc == 0
    manifest = json.loads(capsys.readouterr().out)
    assert manifest["name"] == "attestline-ci"
    assert manifest["hook_attributes"]["url"] == ("https://pm.example.com/v1/webhooks/github")


def test_github_app_manifest_requires_webhook_url(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    rc = main(["github-app", "manifest"])
    assert rc == 2
    assert "--webhook-url is required" in capsys.readouterr().err


def test_github_app_unconfigured_returns_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    for var in (
        "ATTESTLINE_GITHUB_APP_ID",
        "ATTESTLINE_GITHUB_APP_PRIVATE_KEY",
        "ATTESTLINE_GITHUB_APP_PRIVATE_KEY_PATH",
    ):
        monkeypatch.delenv(var, raising=False)
    rc = main(["github-app", "token", "--installation-id", "123"])
    assert rc == 2
    assert "GitHub App is not configured" in capsys.readouterr().err


def test_dashboard_outputs_summary(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    repo = _build_repo(tmp_path)
    (repo / "PROJECT_SPEC.md").write_text("# Spec\n\n- `Widget.widget_id: str`\n", encoding="utf-8")
    rc = main(
        [
            "dashboard",
            "--repo",
            str(repo),
            "--prd",
            "PROJECT_SPEC.md",
            "--json",
        ]
    )
    assert rc == 0
    summary = json.loads(capsys.readouterr().out)
    assert summary["models_count"] >= 1
    assert "alignment_score" in summary
    assert summary["status"] in {"DONE", "DONE_WITH_CONCERNS", "DRIFT"}


def test_dashboard_missing_repo_errors(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    rc = main(["dashboard", "--repo", str(tmp_path / "nope"), "--prd", "SPEC.md"])
    assert rc == 2
    assert "does not exist" in capsys.readouterr().err


def test_federate_index_only(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    repo_a = _build_repo(tmp_path / "a")
    repo_b = _build_repo(tmp_path / "b")
    rc = main(
        [
            "federate",
            "--repos",
            f"api={repo_a}",
            f"web={repo_b}",
            "--json",
        ]
    )
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    model_names = {m["name"] for m in out["models"]}
    assert "Widget" in model_names


def test_federate_requires_prd_file(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    repo = _build_repo(tmp_path)
    rc = main(
        [
            "federate",
            "--repos",
            f"api={repo}",
            "--prd",
            str(tmp_path / "missing.md"),
        ]
    )
    assert rc == 2
    assert "not found" in capsys.readouterr().err
