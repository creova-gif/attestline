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

Case kinds:

- ``drift_recall`` — index ``repo/``, run ``check_spec_drift`` on
  ``prd.md``, score findings against ``expected.json``.
- ``flags_audit`` — run ``audit_feature_flags_and_rollout`` on
  ``prd.md`` + ``repo/``, compare report counts to ``expected.json``.
- ``federated_drift`` — index every directory under ``repos/<alias>/``,
  merge via ``index_federated_repos``, score drift findings.
- ``ticket_sync`` — audit ``ticket.md`` (metadata in ``ticket.json``)
  against ``repo/`` via ``audit_ticket_against_repo``, score drift and
  assert comment markers.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from attestline.drift import check_spec_drift
from attestline.feature_flags import audit_feature_flags_and_rollout
from attestline.federation import index_federated_repos
from attestline.indexer import index_repository
from attestline.models import DriftReport
from attestline.tickets import audit_ticket_against_repo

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
    """Assertions for a ``drift_recall`` case (also reused by ``federated_drift``)."""

    model_config = ConfigDict(frozen=True)

    kind: str
    seeded_mismatches: int = Field(ge=0)
    min_recall: float = Field(default=1.0, ge=0.0, le=1.0)
    mismatch_categories: list[str] = Field(default_factory=list)
    min_fabricated_citations: int = Field(default=0, ge=0)
    max_unflagged_fabricated: int = Field(default=0, ge=0)


class FlagsAuditExpected(BaseModel):
    """Assertions for a ``flags_audit`` case."""

    model_config = ConfigDict(frozen=True)

    kind: str
    total_repo_flags: int = Field(ge=0)
    referenced_flags: int = Field(ge=0)
    missing_prd_flags: int = Field(ge=0)
    undocumented_repo_flags: int = Field(ge=0)
    rollback_ready: bool


class TicketSyncExpected(BaseModel):
    """Assertions for a ``ticket_sync`` case."""

    model_config = ConfigDict(frozen=True)

    kind: str
    ticket_id: str = Field(min_length=1)
    seeded_mismatches: int = Field(ge=0)
    min_recall: float = Field(default=1.0, ge=0.0, le=1.0)
    mismatch_categories: list[str] = Field(default_factory=list)
    min_fabricated_citations: int = Field(default=0, ge=0)
    comment_must_contain: list[str] = Field(default_factory=list)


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


def _score_drift_report(
    case_id: str,
    report: DriftReport,
    *,
    seeded_mismatches: int,
    min_recall: float,
    mismatch_categories: list[str],
    min_fabricated_citations: int,
    max_unflagged_fabricated: int,
) -> DatasetCaseResult:
    categories = set(mismatch_categories) or _DRIFT_MISMATCH_CATEGORIES
    detected = sum(1 for f in report.findings if f.category in categories)
    if seeded_mismatches > 0:
        recall = detected / seeded_mismatches
        recall_ok = recall >= min_recall
    else:
        # Negative case: nothing should be flagged at all.
        recall = 1.0 if detected == 0 else 0.0
        recall_ok = detected == 0
    unflagged_fabricated = max(0, min_fabricated_citations - report.fabricated_citations_count)
    passed = recall_ok and unflagged_fabricated <= max_unflagged_fabricated

    return DatasetCaseResult(
        case_id=case_id,
        passed=passed,
        detail=(
            f"drift findings {detected}/{seeded_mismatches} seeded; "
            f"fabricated citations flagged: {report.fabricated_citations_count}"
        ),
        metrics={
            "recall": round(recall, 4),
            "findings": float(len(report.findings)),
            "fabricated_flagged": float(report.fabricated_citations_count),
        },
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
    return _score_drift_report(case_dir.name, report, **expected.model_dump(exclude={"kind"}))


def _run_flags_audit_case(case_dir: Path) -> DatasetCaseResult:
    expected = FlagsAuditExpected.model_validate(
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

    report = audit_feature_flags_and_rollout(
        prd_path.read_text(encoding="utf-8"), repo_dir
    )
    actual = {
        "total_repo_flags": report.total_repo_flags,
        "referenced_flags": len(report.referenced_flags),
        "missing_prd_flags": len(report.missing_prd_flags),
        "undocumented_repo_flags": len(report.undocumented_repo_flags),
        "rollback_ready": report.rollback_ready,
    }
    wanted = expected.model_dump(exclude={"kind"})
    mismatched = {key: (wanted[key], actual[key]) for key in wanted if actual[key] != wanted[key]}
    return DatasetCaseResult(
        case_id=case_dir.name,
        passed=not mismatched,
        detail=(
            f"flag audit matched {len(wanted) - len(mismatched)}/{len(wanted)} assertions"
            + (f"; mismatches: {mismatched}" if mismatched else "")
        ),
        metrics={key: float(value) for key, value in actual.items() if isinstance(value, int)},
    )


def _run_federated_drift_case(case_dir: Path) -> DatasetCaseResult:
    expected = DriftRecallExpected.model_validate(
        json.loads((case_dir / "expected.json").read_text(encoding="utf-8"))
    )
    repos_dir = case_dir / "repos"
    prd_path = case_dir / "prd.md"
    if not repos_dir.is_dir() or not prd_path.is_file():
        return DatasetCaseResult(
            case_id=case_dir.name,
            passed=False,
            detail="case missing repos/ fixture directories or prd.md",
        )

    named_roots = [(d.name, d) for d in sorted(repos_dir.iterdir()) if d.is_dir()]
    repo_map = index_federated_repos(named_roots)
    report = check_spec_drift(
        prd_path.read_text(encoding="utf-8"),
        repo_map,
        prd_path=prd_path.name,
    )
    return _score_drift_report(case_dir.name, report, **expected.model_dump(exclude={"kind"}))


def _run_ticket_sync_case(case_dir: Path) -> DatasetCaseResult:
    expected = TicketSyncExpected.model_validate(
        json.loads((case_dir / "expected.json").read_text(encoding="utf-8"))
    )
    ticket_meta_path = case_dir / "ticket.json"
    ticket_md_path = case_dir / "ticket.md"
    repo_dir = case_dir / "repo"
    if not ticket_meta_path.is_file() or not ticket_md_path.is_file() or not repo_dir.is_dir():
        return DatasetCaseResult(
            case_id=case_dir.name,
            passed=False,
            detail="case missing ticket.json, ticket.md, or repo/ fixture",
        )

    meta = json.loads(ticket_meta_path.read_text(encoding="utf-8"))
    if meta.get("ticket_id") != expected.ticket_id:
        return DatasetCaseResult(
            case_id=case_dir.name,
            passed=False,
            detail=f"ticket.json id {meta.get('ticket_id')} != expected {expected.ticket_id}",
        )

    repo_map = index_repository(repo_dir)
    report = audit_ticket_against_repo(
        meta["ticket_id"],
        meta.get("title", ""),
        ticket_md_path.read_text(encoding="utf-8"),
        repo_map,
        provider=meta.get("provider", "linear"),
        repo_root=repo_dir,
    )
    scored = _score_drift_report(
        case_dir.name,
        report.drift_report,
        seeded_mismatches=expected.seeded_mismatches,
        min_recall=expected.min_recall,
        mismatch_categories=expected.mismatch_categories,
        min_fabricated_citations=expected.min_fabricated_citations,
        max_unflagged_fabricated=0,
    )
    missing_markers = [m for m in expected.comment_must_contain if m not in report.comment_markdown]
    return DatasetCaseResult(
        case_id=case_dir.name,
        passed=scored.passed and not missing_markers,
        detail=scored.detail + (f"; comment missing markers: {missing_markers}" if missing_markers else ""),
        metrics=scored.metrics,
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
        elif entry.kind == "flags_audit":
            results.append(_run_flags_audit_case(case_dir))
        elif entry.kind == "federated_drift":
            results.append(_run_federated_drift_case(case_dir))
        elif entry.kind == "ticket_sync":
            results.append(_run_ticket_sync_case(case_dir))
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
