"""Tests for the unified data-portability export (brand-trust moat)."""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import pytest

from attestline.cli import main
from attestline.portability import EXPORT_SCHEMA, ExportManifest, export_bundle


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def test_export_bundle_writes_manifest_and_components(tmp_path: Path) -> None:
    verdicts = tmp_path / "v.jsonl"
    verdicts.write_text('{"fingerprint": "abcdef0123456789", "verdict": "fixed"}\n')
    audit = tmp_path / "audit.jsonl"
    audit.write_text('{"event": "e1"}\n{"event": "e2"}\n')
    rotated = tmp_path / "audit.jsonl.1"
    rotated.write_text('{"event": "old"}\n')

    manifest = export_bundle(
        audit_paths=[rotated, audit],
        verdict_path=verdicts,
        out_dir=tmp_path / "out",
    )

    assert manifest.schema_ == EXPORT_SCHEMA
    assert (tmp_path / "out" / "manifest.json").is_file()
    audit_files = [c.file for c in manifest.components.values() if c.file.startswith("audit/")]
    assert sorted(audit_files) == ["audit/audit.jsonl", "audit/audit.jsonl.1"]
    # verbatim copies preserve hash-chain verifiability
    assert (tmp_path / "out" / "audit" / "audit.jsonl").read_bytes() == audit.read_bytes()
    assert manifest.components["verdicts"].records == 1
    assert manifest.components["verdicts"].sha256 == _sha256(verdicts.read_bytes())
    assert "orgs (no org store configured)" in manifest.skipped


def test_export_bundle_scopes_org_id(tmp_path: Path) -> None:
    manifest = export_bundle(out_dir=tmp_path / "o", org_id="acme")
    assert manifest.org_id == "acme"


def test_export_manifest_json_roundtrip(tmp_path: Path) -> None:
    manifest = export_bundle(out_dir=tmp_path / "o")
    payload = json.loads((tmp_path / "o" / "manifest.json").read_text())
    assert payload["schema"] == EXPORT_SCHEMA
    parsed = ExportManifest.model_validate(payload)
    assert parsed.skipped == manifest.skipped


def test_export_empty_registry_is_skipped(tmp_path: Path) -> None:
    from attestline.tenancy import OrgRegistry

    manifest = export_bundle(
        org_store=OrgRegistry(tmp_path / "orgs.json"),
        out_dir=tmp_path / "o",
    )
    assert "orgs" not in manifest.components
    assert any("orgs" in s for s in manifest.skipped)


def test_cli_export_full_flow(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    assert main(["orgs", "create", "--name", "Acme", "--store", ".attestline/orgs.json"]) == 0
    verdicts = tmp_path / "verdicts.jsonl"
    verdicts.write_text('{"fingerprint": "abcdef0123456789", "verdict": "wont_fix"}\n')
    out_dir = tmp_path / "export"
    rc = main(
        [
            "export",
            "--out",
            str(out_dir),
            "--store",
            ".attestline/orgs.json",
            "--verdict-store",
            str(verdicts),
        ]
    )
    assert rc == 0
    manifest = json.loads((out_dir / "manifest.json").read_text())
    assert set(manifest["components"]) == {"orgs", "verdicts"}
    orgs = json.loads((out_dir / "orgs.json").read_text())["orgs"]
    assert len(orgs) == 1 and orgs[0]["org_id"] == "acme"
    # plaintext keys are never persisted anywhere to export
    exported_orgs = (out_dir / "orgs.json").read_text()
    assert "alk_" not in exported_orgs and "pmk_" not in exported_orgs


def test_cli_export_org_scope_filters_orgs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    main(["orgs", "create", "--name", "Acme", "--store", ".attestline/orgs.json"])
    main(["orgs", "create", "--name", "Beta", "--store", ".attestline/orgs.json"])
    out_dir = tmp_path / "export"
    assert (
        main(
            [
                "export",
                "--out",
                str(out_dir),
                "--store",
                ".attestline/orgs.json",
                "--org-id",
                "acme",
            ]
        )
        == 0
    )
    orgs = json.loads((out_dir / "orgs.json").read_text())["orgs"]
    assert [o["org_id"] for o in orgs] == ["acme"]


def test_cli_export_artifact_backend_env_fallback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Regression: --artifacts-backend used to default to "file", making
    # ATTESTLINE_ARTIFACT_BACKEND dead for export — a sqlite store was
    # opened as JSON and crashed on decode.
    monkeypatch.chdir(tmp_path)
    db = tmp_path / "artifacts.db"
    monkeypatch.setenv("ATTESTLINE_ARTIFACT_BACKEND", "sqlite")
    monkeypatch.setenv("ATTESTLINE_ARTIFACT_STORE", str(db))
    assert main(["demo"]) == 0
    out_dir = tmp_path / "export"
    assert main(["export", "--out", str(out_dir)]) == 0
    manifest = json.loads((out_dir / "manifest.json").read_text())
    assert "artifacts" in manifest["components"]
    assert manifest["components"]["artifacts"]["records"] > 0


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))
