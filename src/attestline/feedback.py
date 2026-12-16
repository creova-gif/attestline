"""Opt-in finding-verdict capture — the authorized feedback & exception
taxonomy capability (proprietary-resources moat).

Users label drift findings with an outcome verdict (true positive, false
positive, wont-fix, fixed, duplicate) plus an optional exception category.
Labels persist to a local append-only JSONL store — never uploaded, always
exportable. Exported verdicts let a design partner share an authorized,
provenance-clean exception taxonomy that can grow the versioned benchmark
dataset without touching customer data (AGENTS rule 5: no reuse without
explicit authorization — export is a deliberate user action).
"""

from __future__ import annotations

import hashlib
import json
import threading
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from attestline.audit_log import FileAuditStore, _ensure_owner_only
from attestline.models import DriftFinding, DriftReport

DEFAULT_VERDICT_STORE = Path(".attestline") / "finding-verdicts.jsonl"
EXPORT_SCHEMA = "attestline.finding-verdicts/1"


def _utcnow() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


class Verdict(StrEnum):
    TRUE_POSITIVE = "true_positive"
    FALSE_POSITIVE = "false_positive"
    WONT_FIX = "wont_fix"
    FIXED = "fixed"
    DUPLICATE = "duplicate"


class ExceptionCategory(StrEnum):
    """Why a finding is or isn't actionable — the compounding taxonomy."""

    GENERATED_CODE = "generated_code"
    VENDORED_CODE = "vendored_code"
    INTENTIONAL_DIVERGENCE = "intentional_divergence"
    OUTDATED_SPEC = "outdated_spec"
    TEMPLATE_BOILERPLATE = "template_boilerplate"
    TEST_FIXTURE = "test_fixture"
    ENVIRONMENT_SPECIFIC = "environment_specific"
    OTHER = "other"


class FindingVerdict(BaseModel):
    """One recorded verdict. ``fingerprint`` re-identifies the same finding
    across runs; snapshot fields keep the export self-contained."""

    model_config = ConfigDict(frozen=True)

    fingerprint: str = Field(min_length=8, max_length=64)
    verdict: Verdict
    exception_category: ExceptionCategory | None = None
    note: str = Field(default="", max_length=1000)
    timestamp: str
    drift_category: str = ""
    spec_reference: str = ""
    code_citation: str = ""


def finding_fingerprint(finding: DriftFinding) -> str:
    """Stable 16-hex id for a finding — same content, same id, any run."""
    canonical = json.dumps(
        {
            "category": str(finding.category),
            "spec_reference": finding.spec_reference,
            "code_citation": finding.code_citation or "",
            "message": finding.message,
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]


def load_report_findings(report_path: Path) -> list[DriftFinding]:
    """Parse a ``drift --json`` report file into findings."""
    payload: dict[str, Any] = json.loads(report_path.read_text(encoding="utf-8"))
    return DriftReport.model_validate(payload).findings


class VerdictStore:
    """Append-only JSONL store for finding verdicts (0600, local-only)."""

    def __init__(self, store_path: Path | str) -> None:
        self._path = Path(store_path)
        self._lock = threading.Lock()

    @property
    def store_path(self) -> Path:
        return self._path

    def record(
        self,
        verdict: FindingVerdict,
        *,
        audit: FileAuditStore | None = None,
    ) -> FindingVerdict:
        """Append a verdict; emits a ``feedback_verdict`` audit event when an
        audit store is configured (zero unlogged state mutations)."""
        line = verdict.model_dump_json() + "\n"
        with self._lock:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            _ensure_owner_only(self._path)
            with self._path.open("a", encoding="utf-8") as handle:
                handle.write(line)
        if audit is not None:
            audit.append(
                "feedback_verdict",
                {
                    "fingerprint": verdict.fingerprint,
                    "verdict": verdict.verdict.value,
                    "exception_category": (
                        verdict.exception_category.value if verdict.exception_category else ""
                    ),
                },
            )
        return verdict

    def labels(self) -> list[FindingVerdict]:
        """Read all recorded verdicts; a malformed tail line is skipped."""
        if not self._path.is_file():
            return []
        out: list[FindingVerdict] = []
        for line in self._path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                out.append(FindingVerdict.model_validate_json(line))
            except ValueError:
                continue
        return out


def make_verdict(
    *,
    fingerprint: str,
    verdict: str,
    exception_category: str | None = None,
    note: str = "",
    finding: DriftFinding | None = None,
) -> FindingVerdict:
    """Build a validated verdict, carrying the finding snapshot when known."""
    return FindingVerdict(
        fingerprint=fingerprint,
        verdict=Verdict(verdict),
        exception_category=(ExceptionCategory(exception_category) if exception_category else None),
        note=note,
        timestamp=_utcnow(),
        drift_category=str(finding.category) if finding else "",
        spec_reference=finding.spec_reference if finding else "",
        code_citation=finding.code_citation or "" if finding else "",
    )


def export_labels(store_path: Path | str, *, fmt: str = "json") -> str:
    """Portable export: a schema-versioned JSON document or raw JSONL.

    Explicitly user-invoked — the only way labels leave the machine.
    """
    labels = VerdictStore(store_path).labels()
    if fmt == "jsonl":
        return "".join(v.model_dump_json() + "\n" for v in labels)
    if fmt != "json":
        raise ValueError(f"unsupported export format: {fmt!r}")
    return json.dumps(
        {
            "schema": EXPORT_SCHEMA,
            "exported_at": _utcnow(),
            "labels": [v.model_dump(mode="json") for v in labels],
        },
        indent=2,
    )
