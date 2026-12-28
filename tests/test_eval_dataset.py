"""Tests for the versioned benchmark dataset (evals/dataset/)."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from attestline.eval_dataset import (
    DatasetManifest,
    case_tree_hash,
    load_manifest,
    run_dataset,
    verify_manifest,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
DATASET_DIR = REPO_ROOT / "evals" / "dataset"


def _copy_dataset(tmp_path: Path) -> Path:
    dest = tmp_path / "dataset"
    shutil.copytree(DATASET_DIR, dest)
    return dest


def test_manifest_loads_and_declares_provenance() -> None:
    manifest = load_manifest(DATASET_DIR)
    assert manifest.dataset_version
    assert len(manifest.cases) >= 2
    for case in manifest.cases:
        assert case.provenance.source
        assert case.provenance.license
        assert case.provenance.data_rights
        assert len(case.tree_sha256) == 64


def test_manifest_verification_passes_on_pristine_dataset() -> None:
    result = verify_manifest(DATASET_DIR)
    assert result.ok, result.errors
    assert result.cases_checked == len(load_manifest(DATASET_DIR).cases)


def test_manifest_verification_detects_tampered_case(tmp_path: Path) -> None:
    dataset = _copy_dataset(tmp_path)
    prd = dataset / "cases" / "drift-recall-seeded" / "prd.md"
    prd.write_text(prd.read_text(encoding="utf-8") + "\n- tampered line\n", encoding="utf-8")
    result = verify_manifest(dataset)
    assert not result.ok
    assert any("tree hash mismatch" in e for e in result.errors)


def test_manifest_verification_detects_missing_case(tmp_path: Path) -> None:
    dataset = _copy_dataset(tmp_path)
    shutil.rmtree(dataset / "cases" / "drift-clean-baseline")
    result = verify_manifest(dataset)
    assert not result.ok
    assert any("case directory missing" in e for e in result.errors)


def test_case_tree_hash_is_deterministic_and_sensitive(tmp_path: Path) -> None:
    dataset = _copy_dataset(tmp_path)
    case_dir = dataset / "cases" / "drift-recall-seeded"
    before = case_tree_hash(case_dir)
    assert case_tree_hash(case_dir) == before
    (case_dir / "repo" / "app" / "extra.py").write_text("x = 1\n", encoding="utf-8")
    assert case_tree_hash(case_dir) != before


def test_run_dataset_executes_all_cases() -> None:
    result = run_dataset(DATASET_DIR)
    assert result.manifest_ok
    assert result.passed, [r.detail for r in result.case_results if not r.passed]
    assert result.cases_passed == result.cases_total >= 2
    seeded = next(r for r in result.case_results if r.case_id == "drift-recall-seeded")
    assert seeded.metrics["recall"] == 1.0
    assert seeded.metrics["fabricated_flagged"] >= 2


def test_run_dataset_fails_closed_on_corrupt_manifest(tmp_path: Path) -> None:
    dataset = _copy_dataset(tmp_path)
    (dataset / "cases" / "drift-clean-baseline" / "expected.json").write_text(
        json.dumps({"kind": "drift_recall", "seeded_mismatches": 999}),
        encoding="utf-8",
    )
    result = run_dataset(dataset)
    assert not result.passed
    assert not result.manifest_ok


def test_run_dataset_fails_when_case_expectations_unmet(tmp_path: Path) -> None:
    dataset = _copy_dataset(tmp_path)
    expected_path = dataset / "cases" / "drift-recall-seeded" / "expected.json"
    expected = json.loads(expected_path.read_text(encoding="utf-8"))
    expected["seeded_mismatches"] = 99
    expected_path.write_text(json.dumps(expected), encoding="utf-8")
    # Refresh the manifest hash so only the *assertion* fails, not integrity.
    manifest = load_manifest(dataset)
    updated = [
        entry.model_copy(update={"tree_sha256": case_tree_hash(dataset / entry.path)})
        for entry in manifest.cases
    ]
    new_manifest = DatasetManifest(
        dataset_version=manifest.dataset_version,
        generated=manifest.generated,
        description=manifest.description,
        cases=updated,
    )
    (dataset / "manifest.json").write_text(
        json.dumps(new_manifest.model_dump(mode="json"), indent=2), encoding="utf-8"
    )
    result = run_dataset(dataset)
    assert result.manifest_ok
    assert not result.passed


def test_dataset_covers_all_declared_case_kinds() -> None:
    result = run_dataset(DATASET_DIR)
    by_id = {r.case_id: r for r in result.case_results}
    assert by_id["telemetry-drift-seeded"].passed
    assert by_id["flags-audit-seeded"].passed
    assert by_id["federated-drift-seeded"].passed
    assert by_id["ticket-sync-seeded"].passed
    assert by_id["schedule-cpm-seeded"].passed
    assert by_id["schedule-cycle-seeded"].passed
    assert by_id["comms-ingest-seeded"].passed
    assert result.cases_total == 9


def test_schedule_cpm_case_reports_cycle_and_unscheduled() -> None:
    result = run_dataset(DATASET_DIR)
    cycle_case = next(
        r for r in result.case_results if r.case_id == "schedule-cycle-seeded"
    )
    assert cycle_case.passed
    assert cycle_case.metrics["cycles"] == 1.0


def test_comms_ingestion_case_rejects_tampered_and_replayed() -> None:
    result = run_dataset(DATASET_DIR)
    comms_case = next(
        r for r in result.case_results if r.case_id == "comms-ingest-seeded"
    )
    assert comms_case.passed
    assert comms_case.metrics["verified"] == 4.0
    assert comms_case.metrics["rejected"] == 3.0
    assert comms_case.metrics["stored"] == 2.0


def test_comms_ingestion_case_fails_when_assertions_unmet(tmp_path: Path) -> None:
    dataset = _copy_dataset(tmp_path)
    expected_path = dataset / "cases" / "comms-ingest-seeded" / "expected.json"
    expected = json.loads(expected_path.read_text(encoding="utf-8"))
    expected["must_ignore"] = ["slack-message.json"]
    expected_path.write_text(json.dumps(expected), encoding="utf-8")
    manifest = load_manifest(dataset)
    updated = [
        entry.model_copy(update={"tree_sha256": case_tree_hash(dataset / entry.path)})
        for entry in manifest.cases
    ]
    (dataset / "manifest.json").write_text(
        json.dumps(
            DatasetManifest(
                dataset_version=manifest.dataset_version,
                generated=manifest.generated,
                description=manifest.description,
                cases=updated,
            ).model_dump(mode="json"),
            indent=2,
        ),
        encoding="utf-8",
    )
    result = run_dataset(dataset)
    assert result.manifest_ok
    assert not result.passed
    comms_case = next(
        r for r in result.case_results if r.case_id == "comms-ingest-seeded"
    )
    assert not comms_case.passed
    assert "expected ignored" in comms_case.detail


def test_flags_audit_case_fails_when_assertions_unmet(tmp_path: Path) -> None:
    dataset = _copy_dataset(tmp_path)
    expected_path = dataset / "cases" / "flags-audit-seeded" / "expected.json"
    expected = json.loads(expected_path.read_text(encoding="utf-8"))
    expected["undocumented_repo_flags"] = 7
    expected_path.write_text(json.dumps(expected), encoding="utf-8")
    manifest = load_manifest(dataset)
    updated = [
        entry.model_copy(update={"tree_sha256": case_tree_hash(dataset / entry.path)})
        for entry in manifest.cases
    ]
    (dataset / "manifest.json").write_text(
        json.dumps(
            DatasetManifest(
                dataset_version=manifest.dataset_version,
                generated=manifest.generated,
                description=manifest.description,
                cases=updated,
            ).model_dump(mode="json"),
            indent=2,
        ),
        encoding="utf-8",
    )
    result = run_dataset(dataset)
    assert result.manifest_ok
    assert not result.passed
    flags_case = next(r for r in result.case_results if r.case_id == "flags-audit-seeded")
    assert not flags_case.passed
    assert "undocumented_repo_flags" in flags_case.detail


@pytest.mark.parametrize("bad_field", ["source", "license", "data_rights"])
def test_manifest_requires_provenance_fields(tmp_path: Path, bad_field: str) -> None:
    dataset = _copy_dataset(tmp_path)
    manifest = json.loads((dataset / "manifest.json").read_text(encoding="utf-8"))
    del manifest["cases"][0]["provenance"][bad_field]
    (dataset / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    result = verify_manifest(dataset)
    assert not result.ok
    assert any("manifest" in e for e in result.errors)
