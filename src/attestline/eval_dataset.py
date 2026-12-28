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
- ``schedule_cpm`` — run ``compute_schedule`` on ``prd.md`` and assert
  item/edge counts, duration, critical path, dependency resolution, and
  cycle/unscheduled reporting.
- ``comms_ingestion`` — replay webhook envelopes under ``payloads/``
  through signature verification, parsing, the org consent gate, and
  artifact storage.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import tempfile
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from attestline.artifacts import FileArtifactStore
from attestline.comms import (
    CommsEventSummary,
    comms_opt_in,
    list_comms_events,
    parse_notion_event,
    parse_slack_event,
    record_comms_event,
    set_comms_opt_in,
    verify_notion_signature,
    verify_slack_signature,
)
from attestline.drift import check_spec_drift
from attestline.feature_flags import audit_feature_flags_and_rollout
from attestline.federation import index_federated_repos
from attestline.indexer import index_repository
from attestline.models import DriftReport
from attestline.schedule import compute_schedule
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


class ScheduleCpmExpected(BaseModel):
    """Assertions for a ``schedule_cpm`` case."""

    model_config = ConfigDict(frozen=True)

    kind: str
    item_count: int = Field(ge=0)
    edge_count: int = Field(ge=0)
    project_duration: int = Field(ge=0)
    critical_path: list[str] = Field(default_factory=list)
    cycle_count: int = Field(default=0, ge=0)
    depends_on: dict[str, list[str]] = Field(default_factory=dict)
    unscheduled: list[str] = Field(default_factory=list)


class CommsPayloadExpectation(BaseModel):
    """Per-payload parse assertions for a ``comms_ingestion`` case."""

    model_config = ConfigDict(frozen=True)

    provider: str = Field(min_length=1)
    event_type: str = Field(min_length=1)
    channel: str = ""
    excerpt_contains: str = ""


class CommsIngestionExpected(BaseModel):
    """Assertions for a ``comms_ingestion`` case."""

    model_config = ConfigDict(frozen=True)

    kind: str
    slack_secret: str = ""
    notion_secret: str = ""
    slack_timestamp: str = ""
    slack_now: float = 0.0
    replay_now: float = 0.0
    must_verify: list[str] = Field(default_factory=list)
    must_reject_bad_secret: list[str] = Field(default_factory=list)
    must_reject_replay: list[str] = Field(default_factory=list)
    must_parse: dict[str, CommsPayloadExpectation] = Field(default_factory=dict)
    must_ignore: list[str] = Field(default_factory=list)
    require_consent_gate: bool = True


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


def _run_schedule_cpm_case(case_dir: Path) -> DatasetCaseResult:
    expected = ScheduleCpmExpected.model_validate(
        json.loads((case_dir / "expected.json").read_text(encoding="utf-8"))
    )
    prd_path = case_dir / "prd.md"
    if not prd_path.is_file():
        return DatasetCaseResult(
            case_id=case_dir.name,
            passed=False,
            detail="case missing prd.md",
        )

    plan = compute_schedule(prd_path.read_text(encoding="utf-8"))
    failures: list[str] = []
    if plan.item_count != expected.item_count:
        failures.append(f"item_count {plan.item_count} != {expected.item_count}")
    if plan.edge_count != expected.edge_count:
        failures.append(f"edge_count {plan.edge_count} != {expected.edge_count}")
    if plan.project_duration != expected.project_duration:
        failures.append(
            f"project_duration {plan.project_duration} != {expected.project_duration}"
        )
    if len(plan.cycles) != expected.cycle_count:
        failures.append(f"cycles {len(plan.cycles)} != {expected.cycle_count}")
    if expected.critical_path and plan.critical_path != expected.critical_path:
        failures.append(f"critical_path {plan.critical_path} != {expected.critical_path}")
    by_id = {item.req_id: item for item in plan.items}
    for req_id, deps in sorted(expected.depends_on.items()):
        item = by_id.get(req_id)
        if item is None:
            failures.append(f"{req_id}: missing from schedule items")
        elif sorted(item.depends_on) != sorted(deps):
            failures.append(
                f"{req_id}: depends_on {sorted(item.depends_on)} != {sorted(deps)}"
            )
    for req_id in expected.unscheduled:
        item = by_id.get(req_id)
        if item is None or item.earliest_finish != 0 or item.critical:
            failures.append(f"{req_id}: expected unscheduled item")
    return DatasetCaseResult(
        case_id=case_dir.name,
        passed=not failures,
        detail=(
            f"schedule plan items={plan.item_count} edges={plan.edge_count} "
            f"duration={plan.project_duration} cycles={len(plan.cycles)}"
            + (f"; failures: {failures}" if failures else "")
        ),
        metrics={
            "items": float(plan.item_count),
            "edges": float(plan.edge_count),
            "project_duration": float(plan.project_duration),
            "cycles": float(len(plan.cycles)),
        },
    )


def _payload_provider(data: dict[str, Any]) -> str:
    """Infer the webhook provider from the envelope shape."""
    return "slack" if data.get("type") in {"event_callback", "url_verification"} else "notion"


def _run_comms_ingestion_case(case_dir: Path) -> DatasetCaseResult:
    expected = CommsIngestionExpected.model_validate(
        json.loads((case_dir / "expected.json").read_text(encoding="utf-8"))
    )
    payloads_dir = case_dir / "payloads"
    if not payloads_dir.is_dir():
        return DatasetCaseResult(
            case_id=case_dir.name,
            passed=False,
            detail="case missing payloads/ fixture directory",
        )

    bodies: dict[str, bytes] = {}
    envelopes: dict[str, dict[str, Any]] = {}
    for path in sorted(payloads_dir.glob("*.json")):
        bodies[path.name] = path.read_bytes()
        envelopes[path.name] = json.loads(bodies[path.name])

    failures: list[str] = []
    summaries: list[CommsEventSummary] = []
    verified_count = 0
    rejected_count = 0

    def slack_signature(body: bytes, secret: str) -> str:
        base = f"v0:{expected.slack_timestamp}:".encode() + body
        digest = hmac.new(secret.encode("utf-8"), base, hashlib.sha256).hexdigest()
        return f"v0={digest}"

    def verify_payload(name: str, secret_suffix: str, now: float) -> bool:
        body = bodies[name]
        data = envelopes[name]
        if _payload_provider(data) == "slack":
            secret = expected.slack_secret + secret_suffix
            return verify_slack_signature(
                body,
                expected.slack_timestamp,
                slack_signature(body, expected.slack_secret),
                secret,
                now=now,
            )
        secret = expected.notion_secret + secret_suffix
        signature = hmac.new(
            expected.notion_secret.encode("utf-8"), body, hashlib.sha256
        ).hexdigest()
        return verify_notion_signature(body, signature, secret)

    for name in expected.must_verify:
        if name not in bodies:
            failures.append(f"{name}: payload file missing")
            continue
        if verify_payload(name, "", expected.slack_now):
            verified_count += 1
        else:
            failures.append(f"{name}: valid signature rejected")

    for name in expected.must_reject_bad_secret:
        if name not in bodies:
            failures.append(f"{name}: payload file missing")
            continue
        if verify_payload(name, "-tampered", expected.slack_now):
            failures.append(f"{name}: tampered-secret signature accepted")
        else:
            rejected_count += 1

    for name in expected.must_reject_replay:
        if name not in bodies:
            failures.append(f"{name}: payload file missing")
            continue
        if verify_payload(name, "", expected.replay_now):
            failures.append(f"{name}: replayed signature accepted")
        else:
            rejected_count += 1

    for name, want in sorted(expected.must_parse.items()):
        data = envelopes.get(name)
        if data is None:
            failures.append(f"{name}: payload file missing")
            continue
        summary = (
            parse_slack_event(data)
            if want.provider == "slack"
            else parse_notion_event(data)
        )
        if summary is None:
            failures.append(f"{name}: expected parsed event, got ignored")
            continue
        if summary.provider != want.provider or summary.event_type != want.event_type:
            failures.append(
                f"{name}: parsed {summary.provider}:{summary.event_type} "
                f"!= {want.provider}:{want.event_type}"
            )
        if want.channel and summary.channel != want.channel:
            failures.append(f"{name}: channel {summary.channel} != {want.channel}")
        if want.excerpt_contains and want.excerpt_contains not in summary.excerpt:
            failures.append(f"{name}: excerpt missing {want.excerpt_contains!r}")
        summaries.append(summary)

    ignored_count = 0
    for name in expected.must_ignore:
        data = envelopes.get(name)
        if data is None:
            failures.append(f"{name}: payload file missing")
            continue
        summary = (
            parse_slack_event(data)
            if _payload_provider(data) == "slack"
            else parse_notion_event(data)
        )
        if summary is not None:
            failures.append(f"{name}: expected ignored, parsed {summary.event_type}")
        else:
            ignored_count += 1

    stored_count = 0
    if expected.require_consent_gate:
        with tempfile.TemporaryDirectory() as tmp_dir:
            store = FileArtifactStore(Path(tmp_dir) / "artifacts.json")
            if comms_opt_in(store, "eval-org"):
                failures.append("consent gate open before opt-in")
            set_comms_opt_in(store, "eval-org", opted_in=True)
            if not comms_opt_in(store, "eval-org"):
                failures.append("consent gate closed after opt-in")
            else:
                for summary in summaries:
                    record_comms_event(store, "eval-org", summary)
                stored = list_comms_events(store, "eval-org", limit=200)
                stored_count = len(stored)
                if stored_count != len(summaries):
                    failures.append(
                        f"stored events {stored_count} != parsed {len(summaries)}"
                    )
                if any(len(event.excerpt) > 500 for event in stored):
                    failures.append("stored excerpt exceeds 500-char truncation cap")

    return DatasetCaseResult(
        case_id=case_dir.name,
        passed=not failures,
        detail=(
            f"comms ingestion verified={verified_count} rejected={rejected_count} "
            f"parsed={len(summaries)} ignored={ignored_count} stored={stored_count}"
            + (f"; failures: {failures}" if failures else "")
        ),
        metrics={
            "verified": float(verified_count),
            "rejected": float(rejected_count),
            "parsed": float(len(summaries)),
            "ignored": float(ignored_count),
            "stored": float(stored_count),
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
        elif entry.kind == "flags_audit":
            results.append(_run_flags_audit_case(case_dir))
        elif entry.kind == "federated_drift":
            results.append(_run_federated_drift_case(case_dir))
        elif entry.kind == "ticket_sync":
            results.append(_run_ticket_sync_case(case_dir))
        elif entry.kind == "schedule_cpm":
            results.append(_run_schedule_cpm_case(case_dir))
        elif entry.kind == "comms_ingestion":
            results.append(_run_comms_ingestion_case(case_dir))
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
