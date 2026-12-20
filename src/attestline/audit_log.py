"""Queryable, append-only persistence for the server's structured audit events.

``api.server._audit()`` emits security-relevant events on the ``attestline.audit``
logger. This module adds a backing store so the Audit Log surface can read
events back per-tenant: a JSON Lines file, one ``AuditEvent`` per line, newest
last. Single-line appends are atomic on POSIX, so the file store is safe under
multiple workers without extra coordination — the same trade-off the org
registry's file backend makes.

Field values are stringified and capped; credential material must never reach
``_audit`` callers in the first place, and the cap bounds record size.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import threading
from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol

from pydantic import BaseModel, ConfigDict, Field

logger = logging.getLogger(__name__)

MAX_FIELD_VALUE_LEN = 500
MAX_READ_BYTES = 8 * 1024 * 1024
DEFAULT_MAX_STORE_BYTES = 32 * 1024 * 1024
_TORN_TAIL_SCAN_BYTES = 1024 * 1024  # window for torn-tail boundary search
DEFAULT_LIMIT = 100
MAX_LIMIT = 500


def _read_tail(path: Path, budget: int) -> bytes:
    """Return at most ``budget`` trailing bytes of ``path``; empty if missing."""
    if budget <= 0 or not path.exists():
        return b""
    with path.open("rb") as handle:
        handle.seek(max(0, path.stat().st_size - budget))
        return handle.read()


def _ensure_owner_only(path: Path) -> None:
    """Create ``path`` with 0600 or tighten an existing permissive mode.

    The audit log carries org ids, client IPs, repo paths, and request ids —
    the threat model lists it as an asset, so it gets the same owner-only
    treatment as the org key store. Runs before each write open because a
    fresh generation after rotation is created by ``open("a")`` under the
    process umask (typically 0644).
    """
    if not path.exists():
        path.touch(mode=0o600)
    elif path.stat().st_mode & 0o777 != 0o600:
        path.chmod(0o600)


class AuditEvent(BaseModel):
    """One persisted audit record.

    ``org_id`` is promoted out of ``fields`` so tenant scoping does not depend
    on field naming; remaining fields are preserved as a string map.

    ``seq``/``chain`` implement the tamper-evident hash chain: each record's
    ``chain`` commits to its full content plus the previous record's chain
    value, so edited, dropped, or reordered events break verification. Both
    are ``None`` on records written before chaining existed — verification
    counts them honestly as unchained instead of rewriting history.
    """

    model_config = ConfigDict(frozen=True)

    event: str
    timestamp: str
    org_id: str = ""
    fields: dict[str, str] = Field(default_factory=dict)
    seq: int | None = None
    chain: str | None = None


class AuditChainVerification(BaseModel):
    """Result of ``verify_audit_chain`` — ok, coverage, and every anomaly."""

    model_config = ConfigDict(frozen=True)

    ok: bool
    events_checked: int = Field(ge=0)
    chained_records: int = Field(ge=0)
    unchained_records: int = Field(ge=0)
    anchor_records: int = Field(default=0, ge=0)
    first_seq: int | None = None
    last_seq: int | None = None
    head_chain: str | None = None
    errors: list[str] = Field(default_factory=list)


_CHAIN_GENESIS = "ATTESTLINE-AUDIT-GENESIS"
_CHAIN_ANCHOR_EVENT = "audit_chain_anchor"


def _chain_hash(prev_chain: str, record: AuditEvent) -> str:
    """sha256 over prev chain + canonical record (all fields except ``chain``)."""
    canonical = json.dumps(
        record.model_dump(mode="json", exclude={"chain"}),
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(f"{prev_chain}\x1e{canonical}".encode()).hexdigest()


def _utcnow() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def _parse_timestamp(value: str) -> datetime | None:
    """ISO-8601 parse; naive inputs are assumed UTC. None on invalid input."""
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed


REDACTED_VALUE = "[REDACTED]"

# Field names whose values are credential-shaped — the whole value is dropped.
# Identifiers (key_id, request_id, org_id) deliberately do NOT match: they are
# required for correlation and carry no secret.
_SENSITIVE_FIELD_RE = re.compile(
    r"(password|passwd|secret|credential|authorization|signature|cookie|token|"
    r"api_?key|access_?key|private_?key|session_?key|signing_?key|dsn)",
    re.IGNORECASE,
)

# Secret-shaped values that must never persist even under an innocent name.
_SECRET_VALUE_RES = (
    re.compile(r"eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}"),  # JWT
    re.compile(r"(?i)bearer[ \t]+[A-Za-z0-9._~+/=-]{8,}"),
    re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----"),
    re.compile(r"(?<![A-Za-z0-9])(?:sk|xox[bpoas]|gh[psuro]|github_pat)[-_][A-Za-z0-9_]{15,}"),
    re.compile(r"(?<![A-Z0-9])AKIA[0-9A-Z]{16}(?![0-9A-Z])"),  # AWS access key id
)


def _redact_value(value: str) -> str:
    """Strip secret-shaped substrings; non-secret context is preserved."""
    for pattern in _SECRET_VALUE_RES:
        value = pattern.sub(REDACTED_VALUE, value)
    return value


def _stringify_fields(fields: Mapping[str, object]) -> dict[str, str]:
    rendered: dict[str, str] = {}
    for key, value in fields.items():
        if key == "org_id":
            continue
        if _SENSITIVE_FIELD_RE.search(key):
            rendered[key] = REDACTED_VALUE
            continue
        rendered[key] = _redact_value(str(value))[:MAX_FIELD_VALUE_LEN]
    return rendered


class AuditStore(Protocol):
    def append(self, event: str, fields: Mapping[str, object] | None = None) -> AuditEvent: ...

    def query(
        self,
        *,
        org_id: str | None = None,
        event: str | None = None,
        since: str | None = None,
        limit: int = DEFAULT_LIMIT,
    ) -> list[AuditEvent]: ...


class FileAuditStore:
    """JSON Lines audit store with bounded, single-generation rotation.

    Appends rotate the live file to ``<path>.1`` once it would exceed
    ``max_bytes``, keeping at most one previous generation. ``os.replace``
    is atomic on POSIX, so a racing worker's open handle lands on the rotated
    generation rather than losing the event — the same multi-worker trade-off
    the org registry's file backend documents. Reads are bounded by
    MAX_READ_BYTES across both generations.
    """

    def __init__(self, store_path: Path | str, *, max_bytes: int = DEFAULT_MAX_STORE_BYTES) -> None:
        self._path = Path(store_path)
        self._max_bytes = max_bytes
        self._lock = threading.Lock()
        self._last_seq: int | None = None  # None = chain head not yet recovered
        self._last_chain = _CHAIN_GENESIS

    @property
    def store_path(self) -> Path:
        return self._path

    @property
    def rotated_path(self) -> Path:
        return self._path.with_name(self._path.name + ".1")

    def _recover_chain_head(self) -> None:
        """Resume seq/chain from the last chained record on disk.

        Scans the live file's tail backwards, then the rotated generation's —
        so a process restart (or a fresh rotation) continues the chain rather
        than forking it. No chained records found means a legacy or empty
        store and the chain starts at genesis.
        """
        for path in (self._path, self.rotated_path):
            raw = _read_tail(path, MAX_READ_BYTES)
            for line in reversed(raw.decode("utf-8", errors="replace").splitlines()):
                line = line.strip()
                if not line:
                    continue
                try:
                    record = AuditEvent.model_validate_json(line)
                except ValueError:
                    continue
                if record.chain and record.seq is not None:
                    self._last_seq = record.seq
                    self._last_chain = record.chain
                    return
        self._last_seq = 0
        self._last_chain = _CHAIN_GENESIS

    def _repair_torn_tail(self) -> None:
        """Restore the newline-terminated invariant after a crash mid-write.

        Every committed record is written as ``json + "\\n"`` in one call, so
        a file whose tail lacks a trailing newline holds an incomplete final
        record — the writer was interrupted. A dangling line that still
        validates as an ``AuditEvent`` lost only its terminator and is kept
        (the newline is restored); an unparseable tail is truncated so
        garbage bytes never ride forward into future rotations. Only the
        tail is repaired — malformed mid-file lines are tamper evidence and
        stay for the verifier to flag. Runs once lazily inside the append
        lock, before chain-head recovery sees the file.
        """
        if not self._path.is_file():
            return
        size = self._path.stat().st_size
        if size == 0:
            return
        with self._path.open("rb") as handle:
            handle.seek(size - 1)
            if handle.read(1) == b"\n":
                return
        tail = _read_tail(self._path, _TORN_TAIL_SCAN_BYTES)
        boundary = tail.rfind(b"\n")
        dangling = tail[boundary + 1 :]
        truncate_at = size - len(dangling)
        try:
            AuditEvent.model_validate_json(dangling.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            with self._path.open("r+b") as handle:
                handle.truncate(truncate_at)
        else:
            with self._path.open("ab") as handle:
                handle.write(b"\n")

    def append(self, event: str, fields: Mapping[str, object] | None = None) -> AuditEvent:
        payload = fields or {}
        with self._lock:
            if self._last_seq is None:
                self._repair_torn_tail()
                self._recover_chain_head()
            prev_seq = self._last_seq or 0
            prev_chain = self._last_chain
            record = AuditEvent(
                event=event,
                timestamp=_utcnow(),
                org_id=str(payload.get("org_id") or ""),
                fields=_stringify_fields(payload),
                seq=prev_seq + 1,
            )
            chain = _chain_hash(prev_chain, record)
            record = record.model_copy(update={"chain": chain})
            self._last_seq = record.seq
            self._last_chain = chain
            line = record.model_dump_json() + "\n"
            # Chain assignment and the write share one critical section —
            # otherwise two threads could interleave and write out-of-order.
            self._path.parent.mkdir(parents=True, exist_ok=True)
            if self._path.exists() and self._path.stat().st_size + len(line) > self._max_bytes:
                os.replace(self._path, self.rotated_path)
                if prev_seq:
                    # Seal the rotated generation: an anchor record at the head
                    # of the new file names the seq and head chain of the
                    # generation just moved aside, so verification can tell
                    # "records legitimately rotated away" from "records
                    # deleted". Forging an anchor requires knowing the real
                    # head chain of the deleted segment — same trust level as
                    # the records themselves.
                    anchor = AuditEvent(
                        event=_CHAIN_ANCHOR_EVENT,
                        timestamp=_utcnow(),
                        fields={
                            "dropped_through_seq": str(prev_seq),
                            "dropped_head_chain": prev_chain,
                        },
                    )
                    with self._path.open("a", encoding="utf-8") as handle:
                        handle.write(anchor.model_dump_json() + "\n")
            _ensure_owner_only(self._path)
            with self._path.open("a", encoding="utf-8") as handle:
                handle.write(line)
        return record

    def query(
        self,
        *,
        org_id: str | None = None,
        event: str | None = None,
        since: str | None = None,
        limit: int = DEFAULT_LIMIT,
    ) -> list[AuditEvent]:
        since_dt: datetime | None = None
        if since is not None:
            since_dt = _parse_timestamp(since)
            if since_dt is None:
                raise ValueError(f"invalid ISO-8601 timestamp: {since!r}")
        with self._lock:
            raw = _read_tail(self._path, MAX_READ_BYTES)
            remaining = MAX_READ_BYTES - len(raw)
            if remaining > 0:
                raw = _read_tail(self.rotated_path, remaining) + raw
        events: list[AuditEvent] = []
        for line in raw.decode("utf-8", errors="replace").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                record = AuditEvent.model_validate_json(line)
            except ValueError:
                continue  # skip malformed or byte-truncated tail lines
            if org_id is not None and record.org_id != org_id:
                continue
            if event is not None and record.event != event:
                continue
            if since_dt is not None:
                record_dt = _parse_timestamp(record.timestamp)
                if record_dt is None or record_dt < since_dt:
                    continue
            events.append(record)
        events.reverse()
        return events[:limit]


def verify_audit_chain(
    store_path: Path | str,
    *,
    checkpoint_seq: int | None = None,
    checkpoint_chain: str | None = None,
) -> AuditChainVerification:
    """Walk the store (rotated generation first, then live) and verify the
    hash chain: every chained record must carry seq = prev+1 and a chain
    value that recomputes exactly.

    Detects edited records (chain mismatch), deleted events (seq gap), and
    reordering. Rotation generations are bridged by ``audit_chain_anchor``
    records written at each new file's head — an anchor names the seq and
    head chain it seals over, so a prefix lost to rotation verifies while a
    prefix deleted by hand does not. Records written before chaining existed
    count as ``unchained_records`` — honest coverage reporting, not a silent
    pass. An unchained record *after* a chained one is itself an anomaly.

    When ``checkpoint_seq`` and ``checkpoint_chain`` are given, they name a
    previously sealed head: the record at that seq must still carry that
    chain (a wholesale rewrite recomputing every hash fails), and the store
    must not end before it (tail truncation — the one gap self-verification
    cannot see). A rotation anchor sealing exactly that seq+chain also
    confirms it. A checkpointed seq absent from surviving history is flagged:
    rotated out of reach, or deleted from inside the surviving range.

    Reads both generations fully (bounded by the store's own 32MB+32MB caps);
    meant for audit/verify invocations, not the query hot path.
    """
    path = Path(store_path)
    rotated = path.with_name(path.name + ".1")
    errors: list[str] = []
    events_checked = chained = unchained = anchors = 0
    prev_seq = 0
    prev_chain = _CHAIN_GENESIS
    first_seq: int | None = None
    last_seq: int | None = None
    head_chain: str | None = None
    checkpoint_seen = False
    for gen_path in (rotated, path):
        if not gen_path.exists():
            continue
        try:
            raw = gen_path.read_bytes()
        except OSError as exc:
            errors.append(f"cannot read {gen_path}: {exc}")
            continue
        for lineno, line in enumerate(raw.decode("utf-8", errors="replace").splitlines(), start=1):
            line = line.strip()
            if not line:
                continue
            try:
                record = AuditEvent.model_validate_json(line)
            except ValueError:
                errors.append(f"{gen_path.name}:{lineno}: malformed record")
                continue
            events_checked += 1
            if record.event == _CHAIN_ANCHOR_EVENT and record.chain is None:
                if lineno != 1:
                    errors.append(f"{gen_path.name}:{lineno}: chain anchor not at generation head")
                    continue
                claimed_seq_raw = record.fields.get("dropped_through_seq", "")
                claimed_chain = record.fields.get("dropped_head_chain", "")
                try:
                    claimed_seq = int(claimed_seq_raw)
                except ValueError:
                    claimed_seq = -1
                if claimed_seq < 0 or not claimed_chain:
                    errors.append(f"{gen_path.name}:{lineno}: malformed chain anchor")
                    continue
                # Once any chain state exists (a verified record or an earlier
                # anchor), the anchor must seal exactly that state. Only the
                # first anchor overall is adopted unconditionally — it declares
                # a prefix dropped before surviving history, which cannot be
                # verified either way.
                established = chained > 0 or anchors > 0
                anchors += 1
                if established and (claimed_seq != prev_seq or claimed_chain != prev_chain):
                    errors.append(
                        f"{gen_path.name}:{lineno}: anchor seals seq {claimed_seq} "
                        f"but the previous generation's chain ended at seq {prev_seq} "
                        "with a different head (anchor forged or generation tampered)"
                    )
                    continue  # keep the observed chain head — don't adopt forged claims
                if checkpoint_seq is not None and claimed_seq == checkpoint_seq:
                    checkpoint_seen = True
                    if claimed_chain != checkpoint_chain:
                        errors.append(
                            f"{gen_path.name}:{lineno}: checkpoint mismatch — anchor seals "
                            f"seq {checkpoint_seq} with a different head (rewrite or forged anchor)"
                        )
                prev_seq = claimed_seq
                prev_chain = claimed_chain
                continue
            if record.chain is None or record.seq is None:
                if chained > 0:
                    errors.append(
                        f"{gen_path.name}:{lineno}: unchained record after chained chain head"
                    )
                unchained += 1
                continue
            chained += 1
            if record.seq != prev_seq + 1:
                errors.append(
                    f"{gen_path.name}:{lineno}: seq {record.seq} expected {prev_seq + 1} "
                    "(deleted or reordered events)"
                )
            expected = _chain_hash(prev_chain, record)
            if record.chain != expected:
                errors.append(f"{gen_path.name}:{lineno}: chain mismatch (record edited or forged)")
            if checkpoint_seq is not None and record.seq == checkpoint_seq:
                checkpoint_seen = True
                if record.chain != checkpoint_chain:
                    errors.append(
                        f"{gen_path.name}:{lineno}: checkpoint mismatch — seq {checkpoint_seq} "
                        "carries a different chain than the sealed head (history rewritten)"
                    )
            if first_seq is None:
                first_seq = record.seq
            last_seq = record.seq
            head_chain = record.chain
            prev_seq = record.seq
            prev_chain = record.chain
    if checkpoint_seq is not None:
        if not checkpoint_seen:
            if last_seq is not None and last_seq < checkpoint_seq:
                errors.append(
                    f"checkpoint seq {checkpoint_seq} is beyond the store's last seq "
                    f"{last_seq} (tail truncated after the sealed head)"
                )
            elif first_seq is not None and first_seq <= checkpoint_seq:
                errors.append(
                    f"checkpoint seq {checkpoint_seq} is missing inside the surviving "
                    "range (record deleted)"
                )
            else:
                errors.append(
                    f"checkpoint seq {checkpoint_seq} not in surviving history — rotated "
                    "out of reach, the chain through that point can no longer be confirmed"
                )
        elif checkpoint_chain is None:
            errors.append("checkpoint_seq given without checkpoint_chain")
    elif checkpoint_chain is not None:
        errors.append("checkpoint_chain given without checkpoint_seq")
    return AuditChainVerification(
        ok=not errors,
        events_checked=events_checked,
        chained_records=chained,
        unchained_records=unchained,
        anchor_records=anchors,
        first_seq=first_seq,
        last_seq=last_seq,
        head_chain=head_chain,
        errors=errors,
    )


def default_audit_store() -> FileAuditStore | None:
    """Resolve the audit store from ATTESTLINE_AUDIT_LOG; unset disables persistence."""
    path = os.environ.get("ATTESTLINE_AUDIT_LOG", "").strip()
    if not path:
        return None
    return FileAuditStore(Path(path).expanduser())


def parse_audit_line(message: str) -> tuple[str, dict[str, str]] | None:
    """Parse an ``event=<name> key=value ...`` audit log record.

    Returns ``None`` for lines that do not start with ``event=``. Tokens
    without ``=`` are folded into the previous field so a trailing value
    containing spaces (e.g. a repo path) survives intact.
    """
    tokens = message.split(" ")
    if not tokens or not tokens[0].startswith("event=") or not tokens[0][6:]:
        return None
    fields: dict[str, str] = {}
    current_key: str | None = None
    for token in tokens[1:]:
        if "=" in token:
            key, _, value = token.partition("=")
            # First occurrence wins: producers emit trusted fields before
            # caller-influenced ones (e.g. request_id from X-Request-ID), so
            # a later duplicate cannot overwrite attribution like org_id.
            if key not in fields:
                fields[key] = value
            current_key = key
        elif current_key is not None:
            fields[current_key] += " " + token
    return tokens[0][6:], fields


class AuditStoreLogHandler(logging.Handler):
    """Persist ``attestline.audit`` logger records into an ``AuditStore``.

    Attaching this handler routes every producer on the audit channel —
    ``api.server._audit`` security events and the org registry's lifecycle
    records (``org_created``, ``org_key_issued``, …) — through one funnel.
    """

    def __init__(self, store: AuditStore) -> None:
        super().__init__()
        self._store = store

    def emit(self, record: logging.LogRecord) -> None:
        parsed = parse_audit_line(record.getMessage())
        if parsed is None:
            return
        event, fields = parsed
        try:
            self._store.append(event, fields)
        except Exception:  # noqa: BLE001 -- emit must never raise into logging
            logger.warning("audit store append failed for event=%s", event)
