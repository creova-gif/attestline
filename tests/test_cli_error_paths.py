from __future__ import annotations

from pathlib import Path

import pytest

from pmcursor.cli import main


def _prd(tmp_path: Path) -> Path:
    prd = tmp_path / "spec.md"
    prd.write_text("# Spec\n\n- `Order` in `models.py`\n")
    return prd


def test_pr_impact_missing_diff_file(tmp_path: Path) -> None:
    assert (
        main(
            [
                "pr-impact",
                "--prd",
                str(_prd(tmp_path)),
                "--repo",
                str(tmp_path),
                "--diff",
                str(tmp_path / "nope.diff"),
            ]
        )
        == 2
    )


def test_pr_impact_rejects_flag_like_base_ref(tmp_path: Path) -> None:
    # Regression: an injection-shaped base ref used to crash with an
    # unhandled ValueError instead of a clean error.
    assert (
        main(
            [
                "pr-impact",
                "--prd",
                str(_prd(tmp_path)),
                "--repo",
                str(tmp_path),
                "--base=-HEAD",
            ]
        )
        == 2
    )


def test_release_notes_rejects_flag_like_base_ref(tmp_path: Path) -> None:
    assert (
        main(
            [
                "release-notes",
                "--prd",
                str(_prd(tmp_path)),
                "--repo",
                str(tmp_path),
                "--base=-x",
            ]
        )
        == 2
    )


@pytest.mark.parametrize("command", ["drift", "checklist", "summarize"])
def test_commands_reject_missing_prd(
    command: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    rc = main(
        [command, "--prd", str(tmp_path / "nope.md"), "--repo", str(tmp_path)]
    )
    assert rc == 2
    assert "not found" in capsys.readouterr().err


def test_ticket_sync_missing_body_and_repo(tmp_path: Path) -> None:
    assert (
        main(
            [
                "ticket-sync",
                "--id",
                "ENG-1",
                "--title",
                "t",
                "--body-file",
                str(tmp_path / "nope.md"),
                "--repo",
                str(tmp_path),
            ]
        )
        == 2
    )
    body = tmp_path / "body.md"
    body.write_text("desc")
    assert (
        main(
            [
                "ticket-sync",
                "--id",
                "ENG-1",
                "--title",
                "t",
                "--body-file",
                str(body),
                "--repo",
                str(tmp_path / "no-repo"),
            ]
        )
        == 2
    )


def test_telemetry_verify_invalid_events_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    bad = tmp_path / "events.json"
    bad.write_text('{"not": "a list"}')
    assert (
        main(
            [
                "telemetry-verify",
                "--events-file",
                str(bad),
                "--repo",
                str(tmp_path),
            ]
        )
        == 2
    )
    assert "Invalid telemetry event" in capsys.readouterr().err


def test_canvas_missing_prd(tmp_path: Path) -> None:
    assert (
        main(
            [
                "canvas",
                "--prd",
                str(tmp_path / "nope.md"),
                "--repo",
                str(tmp_path),
                "--output",
                str(tmp_path / "out.html"),
            ]
        )
        == 2
    )


def test_flags_missing_prd_file(tmp_path: Path) -> None:
    assert (
        main(
            [
                "flags",
                "--repo",
                str(tmp_path),
                "--prd",
                str(tmp_path / "nope.md"),
            ]
        )
        == 2
    )


def test_index_missing_repo(tmp_path: Path) -> None:
    assert main(["index", "--repo", str(tmp_path / "no-repo")]) == 2
