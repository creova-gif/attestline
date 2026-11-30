from __future__ import annotations

import json
from pathlib import Path

import pytest

from pmcursor.cli import main


def _orgs(store: Path, *args: str, backend: str | None = None) -> list[str]:
    argv = ["orgs", *args, "--store", str(store)]
    if backend is not None:
        argv += ["--backend", backend]
    return argv


def test_orgs_create_list_issue_revoke_flow(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    store = tmp_path / "orgs.json"
    assert main(_orgs(store, "create", "--name", "Acme Corp", "--json")) == 0
    created = json.loads(capsys.readouterr().out)
    assert created["org"]["org_id"] == "acme-corp"
    assert created["api_key"].startswith("pmk_")

    assert main(_orgs(store, "list", "--json")) == 0
    listed = json.loads(capsys.readouterr().out)
    assert [o["org_id"] for o in listed["orgs"]] == ["acme-corp"]

    assert main(
        _orgs(
            store,
            "set-github-orgs",
            "--org-id",
            "acme-corp",
            "--github-org",
            "Creova-GIF",
        )
    ) == 0
    capsys.readouterr()

    assert main(_orgs(store, "list")) == 0
    plain = capsys.readouterr().out
    assert "acme-corp" in plain
    assert "1 sso-org(s)" in plain
    assert "0 sso-member(s)" in plain

    assert main(_orgs(store, "issue-key", "--org-id", "acme-corp", "--label", "ci")) == 0
    out = capsys.readouterr().out
    assert "pmk_" in out

    key_id = listed["orgs"][0]["keys"][0]["key_id"]
    assert main(_orgs(store, "revoke-key", "--key-id", key_id)) == 0


def test_orgs_add_remove_root(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    store = tmp_path / "orgs.json"
    main(_orgs(store, "create", "--name", "acme"))
    capsys.readouterr()
    assert main(_orgs(store, "add-root", "--org-id", "acme", "--root", str(tmp_path), "--json")) == 0
    org = json.loads(capsys.readouterr().out)
    assert len(org["workspace_roots"]) == 1
    assert main(_orgs(store, "remove-root", "--org-id", "acme", "--root", str(tmp_path))) == 0


def test_orgs_action_arg_validation(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    store = tmp_path / "orgs.json"
    assert main(_orgs(store, "create")) == 2
    assert main(_orgs(store, "issue-key")) == 2
    assert main(_orgs(store, "revoke-key", "--key-id", "nope")) == 2
    assert main(_orgs(store, "migrate")) == 2
    capsys.readouterr()


def test_orgs_migrate_file_to_sqlite(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    store = tmp_path / "orgs.json"
    db = tmp_path / "orgs.db"
    assert main(_orgs(store, "create", "--name", "acme", "--json")) == 0
    api_key = json.loads(capsys.readouterr().out)["api_key"]

    assert main(
        _orgs(store, "migrate", "--to", "sqlite", "--to-store", str(db), "--json")
    ) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["orgs_imported"] == 1
    assert report["to_backend"] == "sqlite"

    # The migrated plaintext key still resolves on the sqlite store.
    assert main(_orgs(db, "list", "--json", backend="sqlite")) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["orgs"][0]["keys"][0]["key_id"] in api_key


def test_orgs_migrate_refuses_nonempty_dest(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    store = tmp_path / "orgs.json"
    db = tmp_path / "orgs.db"
    main(_orgs(store, "create", "--name", "acme"))
    main(_orgs(db, "create", "--name", "beta", backend="sqlite"))
    capsys.readouterr()
    assert (
        main(_orgs(store, "migrate", "--to", "sqlite", "--to-store", str(db))) == 2
    )
    assert "not empty" in capsys.readouterr().err


def test_orgs_show_details_one_org(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from pmcursor.tenancy import org_registry_for_path

    store = tmp_path / "orgs.json"
    main(_orgs(store, "create", "--name", "acme"))
    main(
        _orgs(
            store,
            "set-github-orgs",
            "--org-id",
            "acme",
            "--github-org",
            "Creova-GIF",
        )
    )
    org_registry_for_path(store).record_sso_sign_in("acme", "octocat")
    capsys.readouterr()

    assert main(_orgs(store, "show", "--org-id", "acme")) == 0
    plain = capsys.readouterr().out
    assert "acme" in plain
    assert "creova-gif" in plain
    assert "octocat" in plain
    assert "member" in plain

    assert main(_orgs(store, "show", "--org-id", "acme", "--json")) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["org_id"] == "acme"
    assert data["github_orgs"] == ["creova-gif"]
    assert data["sso_members"][0]["subject"] == "octocat"

    assert (
        main(_orgs(store, "show", "--org-id", "missing"))
        == 2
    )
    assert "not found" in capsys.readouterr().err


def test_orgs_set_quota(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    store = tmp_path / "orgs.json"
    main(_orgs(store, "create", "--name", "acme"))
    capsys.readouterr()

    assert (
        main(
            _orgs(
                store,
                "set-quota",
                "--org-id",
                "acme",
                "--quota",
                "1000",
                "--json",
            )
        )
        == 0
    )
    body = json.loads(capsys.readouterr().out)
    assert body["monthly_request_quota"] == 1000

    assert main(_orgs(store, "set-quota", "--org-id", "acme")) == 2
    assert main(_orgs(store, "set-quota", "--quota", "5")) == 2
    assert (
        main(
            _orgs(
                store, "set-quota", "--org-id", "ghost", "--quota", "5"
            )
        )
        == 2
    )

    # `orgs show` surfaces the quota + current-period usage.
    assert main(_orgs(store, "show", "--org-id", "acme")) == 0
    out = capsys.readouterr().out
    assert "quota 1000" in out
    assert "usage:" in out
