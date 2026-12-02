"""Persisted verification-run history for /v1/audit-runs.

Drift audits are otherwise stateless: each ``POST /v1/drift/audit`` computes
a fresh ``DriftReport`` and forgets it. This store appends a compact summary
of each run to a JSON Lines file so the workspace can show a real audit
history — score trend, finding counts, and the spec/index revision it ran
against — instead of fabricated run data.

Persistence is opt-in via ``PMCURSOR_RUN_HISTORY``; unset disables it and
``/v1/audit-runs`` reports ``configured=false``. The store mirrors
``FileAuditStore``'s bounded single-generation rotation.
"""

from __future__ import annotations

import os
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol

from pydantic import BaseModel, ConfigDict

from .audit_log import _read_tail
from .models import CompletionStatus, DriftReport

DEFAULT_MAX_STORE_BYTES = 5 * 1024 * 1024
MAX_READ_BYTES = 2 * 1024 * 1024
DEFAULT_LIMIT = 100


class AuditRunRecord(BaseModel):
    """One persisted drift-audit run summary."""

    model_config = ConfigDict(frozen=True)

    timestamp: str
    org_id: str = ""
    repo_root: str = ""
    prd_path: str = ""
    verifier: str = "engine"
    status: CompletionStatus
    score: int
    matched_contracts: int = 0
    total_spec_contracts: int = 0
    citations_checked: int = 0
    fabricated_citations: int = 0
    findings_total: int = 0
    findings_critical: int = 0


class RunHistoryStore(Protocol):
    def append(self, record: AuditRunRecord) -> AuditRunRecord: ...

    def query(
        self, *, org_id: str | None = None, limit: int = DEFAULT_LIMIT
    ) -> list[AuditRunRecord]: ...


def _utcnow() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


class FileRunHistoryStore:
    """JSON Lines run-history store with bounded, single-generation rotation."""

    def __init__(
        self, store_path: Path | str, *, max_bytes: int = DEFAULT_MAX_STORE_BYTES
    ) -> None:
        self._path = Path(store_path)
        self._max_bytes = max_bytes
        self._lock = threading.Lock()

    @property
    def store_path(self) -> Path:
        return self._path

    @property
    def rotated_path(self) -> Path:
        return self._path.with_name(self._path.name + ".1")

    def append(self, record: AuditRunRecord) -> AuditRunRecord:
        line = record.model_dump_json() + "\n"
        with self._lock:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            if (
                self._path.exists()
                and self._path.stat().st_size + len(line) > self._max_bytes
            ):
                os.replace(self._path, self.rotated_path)
            with self._path.open("a", encoding="utf-8") as handle:
                handle.write(line)
        return record

    def query(
        self, *, org_id: str | None = None, limit: int = DEFAULT_LIMIT
    ) -> list[AuditRunRecord]:
        with self._lock:
            raw = _read_tail(self._path, MAX_READ_BYTES)
            remaining = MAX_READ_BYTES - len(raw)
            if remaining > 0:
                raw = _read_tail(self.rotated_path, remaining) + raw
        records: list[AuditRunRecord] = []
        for line in raw.decode("utf-8", errors="replace").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                record = AuditRunRecord.model_validate_json(line)
            except ValueError:
                continue  # skip malformed or byte-truncated tail lines
            if org_id is not None and record.org_id != org_id:
                continue
            records.append(record)
        records.reverse()
        return records[:limit]


def record_from_drift_report(
    report: DriftReport,
    *,
    org_id: str,
    repo_root: str,
    prd_path: str,
) -> AuditRunRecord:
    """Build a run record summarizing a DriftReport."""
    return AuditRunRecord(
        timestamp=_utcnow(),
        org_id=org_id,
        repo_root=str(repo_root),
        prd_path=str(prd_path),
        verifier="engine",
        status=report.status,
        score=report.alignment_score.overall_score,
        matched_contracts=report.matched_contracts,
        total_spec_contracts=report.total_spec_contracts,
        citations_checked=report.total_citations_checked,
        fabricated_citations=report.fabricated_citations_count,
        findings_total=len(report.findings),
        findings_critical=sum(
            1 for f in report.findings if f.severity == "critical"
        ),
    )


def default_run_history_store() -> FileRunHistoryStore | None:
    """Resolve the run-history store from PMCURSOR_RUN_HISTORY."""
    path = os.environ.get("PMCURSOR_RUN_HISTORY", "").strip()
    if not path:
        return None
    return FileRunHistoryStore(Path(path).expanduser())
