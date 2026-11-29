"""Queryable, append-only persistence for the server's structured audit events.

``api.server._audit()`` emits security-relevant events on the ``pmcursor.audit``
logger. This module adds a backing store so the Audit Log surface can read
events back per-tenant: a JSON Lines file, one ``AuditEvent`` per line, newest
last. Single-line appends are atomic on POSIX, so the file store is safe under
multiple workers without extra coordination — the same trade-off the org
registry's file backend makes.

Field values are stringified and capped; credential material must never reach
``_audit`` callers in the first place, and the cap bounds record size.
"""

from __future__ import annotations

import logging
import os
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
DEFAULT_LIMIT = 100
MAX_LIMIT = 500


def _read_tail(path: Path, budget: int) -> bytes:
    """Return at most ``budget`` trailing bytes of ``path``; empty if missing."""
    if budget <= 0 or not path.exists():
        return b""
    with path.open("rb") as handle:
        handle.seek(max(0, path.stat().st_size - budget))
        return handle.read()


class AuditEvent(BaseModel):
    """One persisted audit record.

    ``org_id`` is promoted out of ``fields`` so tenant scoping does not depend
    on field naming; remaining fields are preserved as a string map.
    """

    model_config = ConfigDict(frozen=True)

    event: str
    timestamp: str
    org_id: str = ""
    fields: dict[str, str] = Field(default_factory=dict)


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


def _stringify_fields(fields: Mapping[str, object]) -> dict[str, str]:
    rendered: dict[str, str] = {}
    for key, value in fields.items():
        if key == "org_id":
            continue
        rendered[key] = str(value)[:MAX_FIELD_VALUE_LEN]
    return rendered


class AuditStore(Protocol):
    def append(
        self, event: str, fields: Mapping[str, object] | None = None
    ) -> AuditEvent: ...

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

    def append(
        self, event: str, fields: Mapping[str, object] | None = None
    ) -> AuditEvent:
        payload = fields or {}
        record = AuditEvent(
            event=event,
            timestamp=_utcnow(),
            org_id=str(payload.get("org_id") or ""),
            fields=_stringify_fields(payload),
        )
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


def default_audit_store() -> FileAuditStore | None:
    """Resolve the audit store from PMCURSOR_AUDIT_LOG; unset disables persistence."""
    path = os.environ.get("PMCURSOR_AUDIT_LOG", "").strip()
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
    """Persist ``pmcursor.audit`` logger records into an ``AuditStore``.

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
