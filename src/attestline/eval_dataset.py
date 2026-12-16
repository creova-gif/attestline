"""Versioned benchmark dataset loader, integrity verifier, and case runner.

The proprietary-resources moat requires a *versioned* benchmark dataset with
a provenance manifest (``evals/dataset/manifest.json``) — not just fixtures
hardcoded in the eval runner. Every case directory is pinned by a
deterministic tree hash so silent edits to the benchmark corpus are
detectable, and every case declares provenance + data rights so no
customer-sourced material can slip in unmarked.

Dataset layout::

    evals/dataset/
        manifest.json            # DatasetManifest
        cases/<case-id>/
            prd.md               # spec under test
            repo/                # fixture repository to index
            expected.json        # assertions (kind-specific)

Currently one case kind: ``drift_recall`` — index ``repo/``, run
``check_spec_drift`` on ``prd.md``, score findings against
``expected.json``.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from attestline.drift import check_spec_drift
from attestline.indexer import index_repository

MANIFEST_FILENAME = "manifest.json"

_DRIFT_MISMATCH_CATEGORIES = {
    "type_mismatch",
    "missing_field",
    "missing_model",
    "method_mismatch",
    "missing_route",
}


class DatasetProvenance(BaseModel):
    """Where a case came from and what rights cover it.

    ``data_rights`` is the honesty field the moat register requires:
    synthetic fixtures state that explicitly; anything derived from real
    customer or third-party material must name the authorization.
    """

    model_config = ConfigDict(frozen=True)

    source: str = Field(min_length=1)
    license: str = Field(min_length=1)
    data_rights: str = Field(min_length=1)
    author: str = ""


class DatasetManifestEntry(BaseModel):
    """One case row in the manifest."""

    model_config = ConfigDict(frozen=True)

    id: str = Field(min_length=1)
    kind: str = Field(min_length=1)
    path: str = Field(min_length=1)
    tree_sha256: str = Field(min_length=64, max_length=64)
    description: str = ""
    provenance: DatasetProvenance


class DatasetManifest(BaseModel):
    """The versioned manifest pinning every case's content hash."""

    model_config = ConfigDict(frozen=True)

    dataset_version: str = Field(min_length=1)
    generated: str = ""
    description: str = ""
    cases: list[DatasetManifestEntry]


class ManifestVerification(BaseModel):
    """Outcome of hashing every case directory against the manifest."""

    model_config = ConfigDict(frozen=True)

    ok: bool
    dataset_version: str = ""
    cases_checked: int = Field(ge=0)
    errors: list[str] = Field(default_factory=list)


class DriftRecallExpected(BaseModel):
    """Assertions for a ``drift_recall`` case."""

    model_config = ConfigDict(frozen=True)

    kind: str
    seeded_mismatches: int = Field(ge=0)
    min_recall: float = Field(default=1.0, ge=0.0, le=1.0)
    mismatch_categories: list[str] = Field(default_factory=list)
    min_fabricated_citations: int = Field(default=0, ge=0)
    max_unflagged_fabricated: int = Field(default=0, ge=0)


class DatasetCaseResult(BaseModel):
    """One executed case."""

    model_config = ConfigDict(frozen=True)

    case_id: str
    passed: bool
    detail: str
    metrics: dict[str, float] = Field(default_factory=dict)


class DatasetRunResult(BaseModel):
    """Manifest verification plus per-case outcomes."""

    model_config = ConfigDict(frozen=True)

    passed: bool
    manifest_ok: bool
    dataset_version: str = ""
    cases_passed: int = Field(default=0, ge=0)
    cases_total: int = Field(default=0, ge=0)
    case_results: list[DatasetCaseResult] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def case_tree_hash(case_dir: Path) -> str:
    """Deterministic sha256 over a case directory's full content.

    Hashes the sorted ``relpath \\x00 file-sha256`` records so file
    additions, deletions, renames, and byte edits all change the digest.
    """
    records: list[str] = []
    for file_path in sorted(case_dir.rglob("*")):
        if file_path.is_file():
            rel = file_path.relative_to(case_dir).as_posix()
            records.append(f"{rel}\x00{_sha256_file(file_path)}")
    return hashlib.sha256("\n".join(records).encode("utf-8")).hexdigest()


def load_manifest(dataset_dir: Path) -> DatasetManifest:
    """Parse and validate ``manifest.json`` under ``dataset_dir``."""
    manifest_path = dataset_dir / MANIFEST_FILENAME
    return DatasetManifest.model_validate(json.loads(manifest_path.read_text(encoding="utf-8")))


def verify_manifest(dataset_dir: Path) -> ManifestVerification:
    """Hash every case directory and compare against the manifest.

    Detects tampered, added-after-approval, or missing case content —
    the integrity half of the provenance story.
    """
    errors: list[str] = []
    try:
        manifest = load_manifest(dataset_dir)
    except (OSError, ValueError) as exc:
        return ManifestVerification(ok=False, cases_checked=0, errors=[f"manifest: {exc}"])

    seen_ids: set[str] = set()
    for entry in manifest.cases:
        if entry.id in seen_ids:
            errors.append(f"{entry.id}: duplicate case id in manifest")
            continue
        seen_ids.add(entry.id)
        case_dir = dataset_dir / entry.path
        if not case_dir.is_dir():
            errors.append(f"{entry.id}: case directory missing: {entry.path}")
            continue
        actual = case_tree_hash(case_dir)
        if actual != entry.tree_sha256:
            errors.append(
                f"{entry.id}: tree hash mismatch "
                f"(manifest {entry.tree_sha256[:12]}… != actual {actual[:12]}…)"
            )
    return ManifestVerification(
        ok=not errors,
        dataset_version=manifest.dataset_version,
        cases_checked=len(manifest.cases),
        errors=errors,
    )


def _run_drift_recall_case(case_dir: Path) -> DatasetCaseResult:
    expected = DriftRecallExpected.model_validate(
        json.loads((case_dir / "expected.json").read_text(encoding="utf-8"))
    )
    repo_dir = case_dir / "repo"
    prd_path = case_dir / "prd.md"
    if not repo_dir.is_dir() or not prd_path.is_file():
        return DatasetCaseResult(
            case_id=case_dir.name,
            passed=False,
            detail="case missing repo/ fixture or prd.md",
        )

    repo_map = index_repository(repo_dir)
    report = check_spec_drift(
        prd_path.read_text(encoding="utf-8"),
        repo_map,
        prd_path=prd_path.name,
        repo_root=repo_dir,
    )

    categories = set(expected.mismatch_categories) or _DRIFT_MISMATCH_CATEGORIES
    detected = sum(1 for f in report.findings if f.category in categories)
    if expected.seeded_mismatches > 0:
        recall = detected / expected.seeded_mismatches
        recall_ok = recall >= expected.min_recall
    else:
        # Negative case: nothing should be flagged at all.
        recall = 1.0 if detected == 0 else 0.0
        recall_ok = detected == 0
    unflagged_fabricated = max(
        0, expected.min_fabricated_citations - report.fabricated_citations_count
    )
    passed = recall_ok and unflagged_fabricated <= expected.max_unflagged_fabricated

    return DatasetCaseResult(
        case_id=case_dir.name,
        passed=passed,
        detail=(
            f"drift findings {detected}/{expected.seeded_mismatches} seeded; "
            f"fabricated citations flagged: {report.fabricated_citations_count}"
        ),
        metrics={
            "recall": round(recall, 4),
            "findings": float(len(report.findings)),
            "fabricated_flagged": float(report.fabricated_citations_count),
        },
    )


def run_dataset(dataset_dir: Path) -> DatasetRunResult:
    """Verify the manifest, then execute every case it pins."""
    verification = verify_manifest(dataset_dir)
    if not verification.ok:
        return DatasetRunResult(
            passed=False,
            manifest_ok=False,
            dataset_version=verification.dataset_version,
            errors=verification.errors,
        )
    manifest = load_manifest(dataset_dir)

    results: list[DatasetCaseResult] = []
    for entry in manifest.cases:
        case_dir = dataset_dir / entry.path
        if entry.kind == "drift_recall":
            results.append(_run_drift_recall_case(case_dir))
        else:
            results.append(
                DatasetCaseResult(
                    case_id=entry.id,
                    passed=False,
                    detail=f"unknown case kind: {entry.kind}",
                )
            )

    passed_count = sum(1 for r in results if r.passed)
    return DatasetRunResult(
        passed=passed_count == len(results),
        manifest_ok=True,
        dataset_version=manifest.dataset_version,
        cases_passed=passed_count,
        cases_total=len(results),
        case_results=results,
    )
