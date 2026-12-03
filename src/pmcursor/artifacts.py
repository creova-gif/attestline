"""Org-scoped product-artifact store for the PMCursor PM-workspace layer.

Artifacts are the durable product entities a team produces — feedback sources,
insights, opportunities, requirements, roadmap items, experiments, releases
and decisions — grouped per organization and, optionally, per product
(workspace slug). Each artifact carries ``evidence_links``: typed references
to other artifacts, verified contracts (``file:line``), telemetry events or
external URLs. Links are what make the evidence chain inspectable — a
requirement cites the opportunity it answers and the contracts it binds.

Backends mirror the org-registry ladder (ADR-022): a JSON file for local and
single-process deployments, SQLite for multi-writer on one host, and
PostgreSQL (``pg_artifacts.PostgresArtifactStore``) for replicated
deployments — selected by ``PMCURSOR_ARTIFACT_BACKEND`` (defaulting to
``PMCURSOR_ORG_BACKEND``, then ``file``). The file backend applies the same
mtime-stamp reload discipline as :class:`tenancy.OrgRegistry` so a running
server observes `pmcursor artifacts` CLI writes.
"""

from __future__ import annotations

import json
import secrets
import sqlite3
import tempfile
import threading
from pathlib import Path
from typing import Any, Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .fields import (
    FieldDefinition,
    validate_attrs_against_fields,
    validate_field_definition,
)
from .fields import effective_fields as effective_fields  # noqa: PLC0414
from .models import RepoMap
from .tenancy import _utcnow

ArtifactKind = Literal[
    "source",
    "insight",
    "opportunity",
    "requirement",
    "roadmap_item",
    "experiment",
    "release",
    "decision",
    "benchmark",
    "comms_event",
]

LinkKind = Literal[
    "artifact",
    "contract",
    "telemetry",
    "external",
]

ENV_ARTIFACT_STORE = "PMCURSOR_ARTIFACT_STORE"
ENV_ARTIFACT_BACKEND = "PMCURSOR_ARTIFACT_BACKEND"
DEFAULT_ARTIFACT_PATH = Path(".pmcursor") / "artifacts.json"
DEFAULT_SQLITE_PATH = Path(".pmcursor") / "artifacts.db"

_KIND_PREFIX: dict[str, str] = {
    "source": "SRC",
    "insight": "INS",
    "opportunity": "OPP",
    "requirement": "REQ",
    "roadmap_item": "RMP",
    "experiment": "EXP",
    "release": "REL",
    "decision": "DEC",
    "benchmark": "BMK",
    "comms_event": "COM",
}

ARTIFACT_KINDS: tuple[str, ...] = tuple(_KIND_PREFIX)


class ArtifactStoreError(RuntimeError):
    """Raised when an artifact-store operation cannot be completed."""


class EvidenceLink(BaseModel):
    """A typed reference from an artifact to supporting evidence.

    ``ref`` is the resolution string interpreted per ``kind``:

    - ``artifact``: another artifact id (``REQ-9f3a2b``)
    - ``contract``: a code contract reference (``file.py:12`` or a contract id)
    - ``telemetry``: a telemetry event name or contract
    - ``external``: a URL or external-system identifier

    ``verified_at`` is stamped when a link is confirmed against its target —
    contract links verified by the indexer carry it; unverified links remain
    visible but distinguishable.
    """

    model_config = ConfigDict(frozen=True)

    kind: LinkKind
    ref: str
    note: str = ""
    verified_at: str | None = None


class Artifact(BaseModel):
    """A durable, org-owned product entity."""

    model_config = ConfigDict(frozen=True)

    artifact_id: str
    org_id: str
    kind: ArtifactKind
    title: str
    body: str = ""
    product: str = ""
    attrs: dict[str, Any] = Field(default_factory=dict)
    links: list[EvidenceLink] = Field(default_factory=list)
    created_at: str
    updated_at: str
    created_by: str = ""


def _new_artifact_id(kind: str) -> str:
    return f"{_KIND_PREFIX[kind]}-{secrets.token_hex(3)}"


class ArtifactStore(Protocol):
    """Common interface for artifact backends (file JSON, SQLite, Postgres).

    Every method takes ``org_id`` — tenant isolation is enforced at the
    store boundary so no API or CLI path can read across orgs.
    """

    @property
    def store_path(self) -> Path: ...

    def verify(self) -> None: ...

    def list_artifacts(
        self,
        org_id: str,
        *,
        kind: str | None = None,
        product: str | None = None,
    ) -> list[Artifact]: ...

    def get_artifact(self, org_id: str, artifact_id: str) -> Artifact | None: ...

    def create_artifact(
        self,
        org_id: str,
        kind: ArtifactKind,
        title: str,
        *,
        body: str = "",
        product: str = "",
        attrs: dict[str, Any] | None = None,
        links: list[EvidenceLink] | None = None,
        created_by: str = "",
    ) -> Artifact: ...

    def update_artifact(
        self,
        org_id: str,
        artifact_id: str,
        *,
        title: str | None = None,
        body: str | None = None,
        product: str | None = None,
        attrs: dict[str, Any] | None = None,
    ) -> Artifact | None: ...

    def add_link(
        self, org_id: str, artifact_id: str, link: EvidenceLink
    ) -> Artifact | None: ...

    def remove_link(
        self, org_id: str, artifact_id: str, kind: str, ref: str
    ) -> Artifact | None: ...

    def delete_artifact(self, org_id: str, artifact_id: str) -> bool: ...

    def list_field_defs(
        self, org_id: str, *, product: str | None = None
    ) -> list[FieldDefinition]: ...

    def upsert_field_def(self, field: FieldDefinition) -> FieldDefinition: ...

    def delete_field_def(
        self, org_id: str, product: str, key: str
    ) -> bool: ...


def _validate_attrs_for_product(
    defs: list[FieldDefinition],
    product: str,
    attrs: dict[str, Any],
    *,
    enforce_required: bool,
) -> None:
    validate_attrs_against_fields(
        effective_fields(defs, product), attrs, enforce_required=enforce_required
    )


def verify_evidence_link(
    store: ArtifactStore,
    org_id: str,
    link: EvidenceLink,
    *,
    repo_map: RepoMap | None = None,
    repo_root: Path | None = None,
) -> str:
    """Validate a link ref against its target; return the verify stamp.

    - ``artifact`` refs must name an existing artifact in the same org.
    - ``contract`` refs are ``path[:line]`` — the file must be in the
      indexed repo (and the line within its length when given); both
      ``repo_map`` and ``repo_root`` are required.
    - ``telemetry`` refs must name an indexed telemetry event (``repo_map``
      required).
    - ``external`` refs are unverifiable by construction — asking for
      verification raises, never fabricates a stamp.

    Raises :class:`ArtifactStoreError` describing the failed check.
    """
    if link.kind == "external":
        raise ArtifactStoreError(
            "external refs cannot be verified against the repo"
        )
    if link.kind == "artifact":
        if store.get_artifact(org_id, link.ref) is None:
            raise ArtifactStoreError(
                f"artifact ref {link.ref!r} does not exist in org {org_id!r}"
            )
        return _utcnow()
    if repo_map is None or repo_root is None:
        raise ArtifactStoreError(
            f"repo_root is required to verify {link.kind} refs"
        )
    if link.kind == "telemetry":
        if link.ref not in {t.event_name for t in repo_map.telemetry}:
            raise ArtifactStoreError(
                f"telemetry event {link.ref!r} not found in repo index"
            )
        return _utcnow()
    # contract: path[:line]
    path_part, _, line_part = link.ref.rpartition(":")
    file_path = path_part if line_part.isdigit() else link.ref
    line_no = int(line_part) if path_part and line_part.isdigit() else None
    if file_path not in set(repo_map.indexed_files):
        raise ArtifactStoreError(
            f"contract ref file {file_path!r} is not in the repo index"
        )
    if line_no is not None:
        try:
            lines = (repo_root / file_path).read_text(
                encoding="utf-8"
            ).splitlines()
        except OSError as exc:
            raise ArtifactStoreError(
                f"contract ref file {file_path!r} unreadable: {exc}"
            ) from exc
        if not 1 <= line_no <= len(lines):
            raise ArtifactStoreError(
                f"contract ref line {line_no} outside {file_path!r}"
                f" ({len(lines)} lines)"
            )
    return _utcnow()


class FileArtifactStore:
    """JSON-file artifact store — the local/single-process default.

    Applies the org registry's discipline: (mtime, size)-stamped reload so
    concurrent `pmcursor artifacts` CLI writes are visible to a running
    server, atomic replace on save, and in-memory rollback when a save
    fails so a failed write never leaves phantom state.
    """

    def __init__(self, store_path: Path) -> None:
        self._store_path = store_path
        self._lock = threading.RLock()
        self._artifacts: dict[tuple[str, str], Artifact] = {}
        self._fields: dict[tuple[str, str, str], FieldDefinition] = {}
        self._stamp: tuple[int, int] = (-1, -1)
        self._load()

    @property
    def store_path(self) -> Path:
        return self._store_path

    def _field_key(self, f: FieldDefinition) -> tuple[str, str, str]:
        return (f.org_id, f.product, f.key)

    def _read_fields(self, data: Any) -> dict[tuple[str, str, str], FieldDefinition]:
        items = data.get("fields") if isinstance(data, dict) else None
        out: dict[tuple[str, str, str], FieldDefinition] = {}
        try:
            for item in items or []:
                field = FieldDefinition.model_validate(item)
                out[self._field_key(field)] = field
        except ValidationError as exc:
            raise ArtifactStoreError(
                f"artifact store {self._store_path} is invalid: {exc}"
            ) from exc
        return out

    def _file_stamp(self) -> tuple[int, int]:
        try:
            st = self._store_path.stat()
        except OSError:
            return (-1, -1)
        return (st.st_mtime_ns, st.st_size)

    def _read_store(self) -> tuple[
        dict[tuple[str, str], Artifact],
        dict[tuple[str, str, str], FieldDefinition],
    ]:
        if not self._store_path.exists():
            return {}, {}
        if not self._store_path.is_file():
            raise ArtifactStoreError(
                f"artifact store {self._store_path} is not a regular file"
            )
        try:
            data = json.loads(self._store_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ArtifactStoreError(
                f"artifact store {self._store_path} is unreadable: {exc}"
            ) from exc
        artifacts = self._parse_artifacts(data)
        return artifacts, self._read_fields(data)

    def _parse_artifacts(
        self, data: Any
    ) -> dict[tuple[str, str], Artifact]:
        items = data.get("artifacts") if isinstance(data, dict) else None
        out: dict[tuple[str, str], Artifact] = {}
        try:
            for item in items or []:
                art = Artifact.model_validate(item)
                out[(art.org_id, art.artifact_id)] = art
        except ValidationError as exc:
            raise ArtifactStoreError(
                f"artifact store {self._store_path} is invalid: {exc}"
            ) from exc
        return out

    def _load_if_changed(self) -> None:
        stamp = self._file_stamp()
        if stamp != self._stamp:
            self._artifacts, self._fields = self._read_store()
            self._stamp = stamp

    def _load(self) -> None:
        with self._lock:
            self._artifacts, self._fields = self._read_store()
            self._stamp = self._file_stamp()

    def _save(self) -> None:
        self._store_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "version": 1,
            "artifacts": [
                a.model_dump(mode="json") for a in self._artifacts.values()
            ],
            "fields": [
                f.model_dump(mode="json") for f in self._fields.values()
            ],
        }
        fd, tmp_name = tempfile.mkstemp(
            dir=self._store_path.parent, prefix=".artifacts-", suffix=".tmp"
        )
        tmp = Path(tmp_name)
        try:
            with open(fd, "w", encoding="utf-8") as fh:
                json.dump(payload, fh, indent=2, sort_keys=True)
                fh.write("\n")
            tmp.replace(self._store_path)
        except BaseException:
            tmp.unlink(missing_ok=True)
            raise
        self._stamp = self._file_stamp()

    def verify(self) -> None:
        parent = self._store_path.parent
        if self._store_path.exists() and not self._store_path.is_file():
            raise ArtifactStoreError(
                f"artifact store {self._store_path} is not a regular file"
            )
        if not parent.exists():
            return
        if not parent.is_dir():
            raise ArtifactStoreError(
                f"artifact store parent {parent} is not a directory"
            )
        if self._store_path.exists():
            self._read_store()

    def list_artifacts(
        self,
        org_id: str,
        *,
        kind: str | None = None,
        product: str | None = None,
    ) -> list[Artifact]:
        with self._lock:
            self._load_if_changed()
            arts = [
                a
                for (oid, _), a in self._artifacts.items()
                if oid == org_id
            ]
            if kind is not None:
                arts = [a for a in arts if a.kind == kind]
            if product is not None:
                arts = [a for a in arts if a.product == product]
            return sorted(arts, key=lambda a: (a.created_at, a.artifact_id))

    def get_artifact(self, org_id: str, artifact_id: str) -> Artifact | None:
        with self._lock:
            self._load_if_changed()
            return self._artifacts.get((org_id, artifact_id))

    def create_artifact(
        self,
        org_id: str,
        kind: ArtifactKind,
        title: str,
        *,
        body: str = "",
        product: str = "",
        attrs: dict[str, Any] | None = None,
        links: list[EvidenceLink] | None = None,
        created_by: str = "",
    ) -> Artifact:
        with self._lock:
            self._load_if_changed()
            _validate_attrs_for_product(
                [
                    f
                    for f in self._fields.values()
                    if f.org_id == org_id
                ],
                product,
                dict(attrs or {}),
                enforce_required=True,
            )
            now = _utcnow()
            art = Artifact(
                artifact_id=_new_artifact_id(kind),
                org_id=org_id,
                kind=kind,
                title=title,
                body=body,
                product=product,
                attrs=dict(attrs or {}),
                links=list(links or []),
                created_at=now,
                updated_at=now,
                created_by=created_by,
            )
            key = (org_id, art.artifact_id)
            self._artifacts[key] = art
            try:
                self._save()
            except Exception:
                del self._artifacts[key]
                raise
            return art

    def _mutate(
        self, org_id: str, artifact_id: str, **changes: Any
    ) -> Artifact | None:
        key = (org_id, artifact_id)
        prior = self._artifacts.get(key)
        if prior is None:
            return None
        updated = prior.model_copy(update={**changes, "updated_at": _utcnow()})
        self._artifacts[key] = updated
        try:
            self._save()
        except Exception:
            self._artifacts[key] = prior
            raise
        return updated

    def update_artifact(
        self,
        org_id: str,
        artifact_id: str,
        *,
        title: str | None = None,
        body: str | None = None,
        product: str | None = None,
        attrs: dict[str, Any] | None = None,
    ) -> Artifact | None:
        with self._lock:
            self._load_if_changed()
            changes: dict[str, Any] = {}
            if title is not None:
                changes["title"] = title
            if body is not None:
                changes["body"] = body
            if product is not None:
                changes["product"] = product
            if product is not None or attrs is not None:
                prior = self._artifacts.get((org_id, artifact_id))
                if prior is None:
                    return None
                target_product = (
                    product if product is not None else prior.product
                )
                # A product move re-validates retained attrs against the
                # destination product's contract even when attrs is unset.
                check_attrs = attrs if attrs is not None else prior.attrs
                _validate_attrs_for_product(
                    [
                        f
                        for f in self._fields.values()
                        if f.org_id == org_id
                    ],
                    target_product,
                    check_attrs,
                    enforce_required=False,
                )
            if attrs is not None:
                changes["attrs"] = attrs
            return self._mutate(org_id, artifact_id, **changes)

    def add_link(
        self, org_id: str, artifact_id: str, link: EvidenceLink
    ) -> Artifact | None:
        with self._lock:
            self._load_if_changed()
            prior = self._artifacts.get((org_id, artifact_id))
            if prior is None:
                return None
            links = [
                l
                for l in prior.links
                if not (l.kind == link.kind and l.ref == link.ref)
            ]
            links.append(link)
            return self._mutate(org_id, artifact_id, links=links)

    def remove_link(
        self, org_id: str, artifact_id: str, kind: str, ref: str
    ) -> Artifact | None:
        with self._lock:
            self._load_if_changed()
            prior = self._artifacts.get((org_id, artifact_id))
            if prior is None:
                return None
            links = [
                l for l in prior.links if not (l.kind == kind and l.ref == ref)
            ]
            if len(links) == len(prior.links):
                return prior
            return self._mutate(org_id, artifact_id, links=links)

    def delete_artifact(self, org_id: str, artifact_id: str) -> bool:
        with self._lock:
            self._load_if_changed()
            key = (org_id, artifact_id)
            if key not in self._artifacts:
                return False
            prior = self._artifacts.pop(key)
            try:
                self._save()
            except Exception:
                self._artifacts[key] = prior
                raise
            return True

    def list_field_defs(
        self, org_id: str, *, product: str | None = None
    ) -> list[FieldDefinition]:
        with self._lock:
            self._load_if_changed()
            defs = [
                f
                for f in self._fields.values()
                if f.org_id == org_id
                and (product is None or f.product == product)
            ]
            return sorted(defs, key=lambda f: (f.product, f.key))

    def upsert_field_def(self, field: FieldDefinition) -> FieldDefinition:
        validated = validate_field_definition(field)
        with self._lock:
            self._load_if_changed()
            key = self._field_key(validated)
            prior = self._fields.get(key)
            if prior is not None:
                validated = validated.model_copy(
                    update={"created_at": prior.created_at}
                ).stamp()
            self._fields[key] = validated
            try:
                self._save()
            except Exception:
                if prior is None:
                    del self._fields[key]
                else:
                    self._fields[key] = prior
                raise
            return validated

    def delete_field_def(
        self, org_id: str, product: str, key: str
    ) -> bool:
        with self._lock:
            self._load_if_changed()
            fkey = (org_id, product, key)
            if fkey not in self._fields:
                return False
            prior = self._fields.pop(fkey)
            try:
                self._save()
            except Exception:
                self._fields[fkey] = prior
                raise
            return True


class SQLiteArtifactStore:
    """SQLite artifact store — multi-writer on one host (WAL).

    Mirrors :class:`SQLiteOrgRegistry`: WAL + busy_timeout, ``BEGIN
    IMMEDIATE`` for multi-statement mutations, links in a child table so
    artifact reads join deterministically.
    """

    def __init__(self, store_path: Path) -> None:
        self._store_path = store_path
        self._lock = threading.RLock()
        store_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(
            store_path, check_same_thread=False, isolation_level=None
        )
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA busy_timeout=5000")
        self._conn.execute("PRAGMA foreign_keys=ON")
        self._init_schema()

    @property
    def store_path(self) -> Path:
        return self._store_path

    def _init_schema(self) -> None:
        with self._conn:
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS artifacts(
                    org_id TEXT NOT NULL,
                    artifact_id TEXT NOT NULL,
                    kind TEXT NOT NULL,
                    title TEXT NOT NULL,
                    body TEXT NOT NULL DEFAULT '',
                    product TEXT NOT NULL DEFAULT '',
                    attrs TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    created_by TEXT NOT NULL DEFAULT '',
                    PRIMARY KEY(org_id, artifact_id)
                );
                CREATE INDEX IF NOT EXISTS idx_artifacts_org_kind
                    ON artifacts(org_id, kind);
                CREATE INDEX IF NOT EXISTS idx_artifacts_org_product
                    ON artifacts(org_id, product);
                CREATE TABLE IF NOT EXISTS artifact_links(
                    org_id TEXT NOT NULL,
                    artifact_id TEXT NOT NULL,
                    link_kind TEXT NOT NULL,
                    ref TEXT NOT NULL,
                    note TEXT NOT NULL DEFAULT '',
                    verified_at TEXT,
                    position INTEGER NOT NULL,
                    PRIMARY KEY(org_id, artifact_id, link_kind, ref),
                    FOREIGN KEY(org_id, artifact_id)
                        REFERENCES artifacts(org_id, artifact_id)
                        ON DELETE CASCADE
                );
                CREATE TABLE IF NOT EXISTS artifact_fields(
                    org_id TEXT NOT NULL,
                    product TEXT NOT NULL DEFAULT '',
                    key TEXT NOT NULL,
                    label TEXT NOT NULL DEFAULT '',
                    field_type TEXT NOT NULL DEFAULT 'string',
                    options TEXT NOT NULL DEFAULT '[]',
                    required INTEGER NOT NULL DEFAULT 0,
                    description TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL DEFAULT '',
                    updated_at TEXT NOT NULL DEFAULT '',
                    PRIMARY KEY(org_id, product, key)
                );
                """
            )

    def verify(self) -> None:
        try:
            self._conn.execute("PRAGMA quick_check(1)").fetchone()
        except sqlite3.Error as exc:
            raise ArtifactStoreError(
                f"artifact store {self._store_path} failed integrity probe: {exc}"
            ) from exc

    def _artifact_from_rows(
        self, row: sqlite3.Row, links: list[sqlite3.Row]
    ) -> Artifact:
        try:
            attrs = json.loads(row["attrs"] or "{}")
        except json.JSONDecodeError:
            attrs = {}
        return Artifact(
            artifact_id=row["artifact_id"],
            org_id=row["org_id"],
            kind=row["kind"],
            title=row["title"],
            body=row["body"],
            product=row["product"],
            attrs=attrs,
            links=[
                EvidenceLink(
                    kind=l["link_kind"],
                    ref=l["ref"],
                    note=l["note"],
                    verified_at=l["verified_at"],
                )
                for l in sorted(links, key=lambda l: l["position"])
            ],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            created_by=row["created_by"],
        )

    def _links_for(self, org_id: str, artifact_id: str) -> list[sqlite3.Row]:
        return list(
            self._conn.execute(
                "SELECT link_kind, ref, note, verified_at, position"
                " FROM artifact_links WHERE org_id=? AND artifact_id=?",
                (org_id, artifact_id),
            )
        )

    def list_artifacts(
        self,
        org_id: str,
        *,
        kind: str | None = None,
        product: str | None = None,
    ) -> list[Artifact]:
        sql = "SELECT * FROM artifacts WHERE org_id=?"
        params: list[Any] = [org_id]
        if kind is not None:
            sql += " AND kind=?"
            params.append(kind)
        if product is not None:
            sql += " AND product=?"
            params.append(product)
        sql += " ORDER BY created_at, artifact_id"
        with self._lock:
            rows = list(self._conn.execute(sql, params))
            return [
                self._artifact_from_rows(r, self._links_for(r["org_id"], r["artifact_id"]))
                for r in rows
            ]

    def get_artifact(self, org_id: str, artifact_id: str) -> Artifact | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM artifacts WHERE org_id=? AND artifact_id=?",
                (org_id, artifact_id),
            ).fetchone()
            if row is None:
                return None
            return self._artifact_from_rows(row, self._links_for(org_id, artifact_id))

    def create_artifact(
        self,
        org_id: str,
        kind: ArtifactKind,
        title: str,
        *,
        body: str = "",
        product: str = "",
        attrs: dict[str, Any] | None = None,
        links: list[EvidenceLink] | None = None,
        created_by: str = "",
    ) -> Artifact:
        now = _utcnow()
        attrs_dict = dict(attrs or {})
        _validate_attrs_for_product(
            self.list_field_defs(org_id), product, attrs_dict,
            enforce_required=True,
        )
        art = Artifact(
            artifact_id=_new_artifact_id(kind),
            org_id=org_id,
            kind=kind,
            title=title,
            body=body,
            product=product,
            attrs=attrs_dict,
            links=list(links or []),
            created_at=now,
            updated_at=now,
            created_by=created_by,
        )
        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                self._conn.execute(
                    "INSERT INTO artifacts"
                    "(org_id, artifact_id, kind, title, body, product,"
                    " attrs, created_at, updated_at, created_by)"
                    " VALUES(?,?,?,?,?,?,?,?,?,?)",
                    (
                        org_id,
                        art.artifact_id,
                        kind,
                        title,
                        body,
                        product,
                        json.dumps(art.attrs, sort_keys=True),
                        now,
                        now,
                        created_by,
                    ),
                )
                self._insert_links(org_id, art.artifact_id, art.links)
                self._conn.execute("COMMIT")
            except Exception:
                self._conn.execute("ROLLBACK")
                raise
            return art

    def _insert_links(
        self, org_id: str, artifact_id: str, links: list[EvidenceLink]
    ) -> None:
        for pos, link in enumerate(links):
            self._conn.execute(
                "INSERT INTO artifact_links"
                "(org_id, artifact_id, link_kind, ref, note, verified_at,"
                " position) VALUES(?,?,?,?,?,?,?)",
                (
                    org_id,
                    artifact_id,
                    link.kind,
                    link.ref,
                    link.note,
                    link.verified_at,
                    pos,
                ),
            )

    def update_artifact(
        self,
        org_id: str,
        artifact_id: str,
        *,
        title: str | None = None,
        body: str | None = None,
        product: str | None = None,
        attrs: dict[str, Any] | None = None,
    ) -> Artifact | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM artifacts WHERE org_id=? AND artifact_id=?",
                (org_id, artifact_id),
            ).fetchone()
            if row is None:
                return None
            sets: list[str] = ["updated_at=?"]
            params: list[Any] = [_utcnow()]
            if title is not None:
                sets.append("title=?")
                params.append(title)
            if body is not None:
                sets.append("body=?")
                params.append(body)
            if product is not None:
                sets.append("product=?")
                params.append(product)
            if product is not None or attrs is not None:
                target_product = product if product is not None else str(
                    row["product"]
                )
                # A product move re-validates retained attrs against the
                # destination product's contract even when attrs is unset.
                check_attrs = (
                    attrs
                    if attrs is not None
                    else json.loads(str(row["attrs"]))
                )
                _validate_attrs_for_product(
                    self.list_field_defs(org_id),
                    target_product,
                    check_attrs,
                    enforce_required=False,
                )
            if attrs is not None:
                sets.append("attrs=?")
                params.append(json.dumps(attrs, sort_keys=True))
            params.extend([org_id, artifact_id])
            self._conn.execute(
                f"UPDATE artifacts SET {', '.join(sets)}"  # noqa: S608
                " WHERE org_id=? AND artifact_id=?",  # `sets` holds literal column names only; all values are bound params
                params,
            )
            return self.get_artifact(org_id, artifact_id)

    def add_link(
        self, org_id: str, artifact_id: str, link: EvidenceLink
    ) -> Artifact | None:
        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                row = self._conn.execute(
                    "SELECT artifact_id FROM artifacts"
                    " WHERE org_id=? AND artifact_id=?",
                    (org_id, artifact_id),
                ).fetchone()
                if row is None:
                    self._conn.execute("COMMIT")
                    return None
                self._conn.execute(
                    "DELETE FROM artifact_links"
                    " WHERE org_id=? AND artifact_id=? AND link_kind=?"
                    " AND ref=?",
                    (org_id, artifact_id, link.kind, link.ref),
                )
                pos = self._conn.execute(
                    "SELECT COALESCE(MAX(position)+1, 0) FROM artifact_links"
                    " WHERE org_id=? AND artifact_id=?",
                    (org_id, artifact_id),
                ).fetchone()[0]
                self._conn.execute(
                    "INSERT INTO artifact_links"
                    "(org_id, artifact_id, link_kind, ref, note, verified_at,"
                    " position) VALUES(?,?,?,?,?,?,?)",
                    (
                        org_id,
                        artifact_id,
                        link.kind,
                        link.ref,
                        link.note,
                        link.verified_at,
                        pos,
                    ),
                )
                self._conn.execute(
                    "UPDATE artifacts SET updated_at=?"
                    " WHERE org_id=? AND artifact_id=?",
                    (_utcnow(), org_id, artifact_id),
                )
                self._conn.execute("COMMIT")
            except Exception:
                self._conn.execute("ROLLBACK")
                raise
            return self.get_artifact(org_id, artifact_id)

    def remove_link(
        self, org_id: str, artifact_id: str, kind: str, ref: str
    ) -> Artifact | None:
        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                self._conn.execute(
                    "DELETE FROM artifact_links"
                    " WHERE org_id=? AND artifact_id=? AND link_kind=?"
                    " AND ref=?",
                    (org_id, artifact_id, kind, ref),
                )
                self._conn.execute(
                    "UPDATE artifacts SET updated_at=?"
                    " WHERE org_id=? AND artifact_id=?",
                    (_utcnow(), org_id, artifact_id),
                )
                self._conn.execute("COMMIT")
            except Exception:
                self._conn.execute("ROLLBACK")
                raise
            return self.get_artifact(org_id, artifact_id)

    def delete_artifact(self, org_id: str, artifact_id: str) -> bool:
        with self._lock:
            cur = self._conn.execute(
                "DELETE FROM artifacts WHERE org_id=? AND artifact_id=?",
                (org_id, artifact_id),
            )
            return cur.rowcount > 0

    @staticmethod
    def _field_from_row(row: sqlite3.Row) -> FieldDefinition:
        try:
            options = json.loads(row["options"] or "[]")
        except json.JSONDecodeError:
            options = []
        return FieldDefinition(
            org_id=row["org_id"],
            product=row["product"],
            key=row["key"],
            label=row["label"],
            field_type=row["field_type"],
            options=options,
            required=bool(row["required"]),
            description=row["description"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    def list_field_defs(
        self, org_id: str, *, product: str | None = None
    ) -> list[FieldDefinition]:
        sql = "SELECT * FROM artifact_fields WHERE org_id=?"
        params: list[Any] = [org_id]
        if product is not None:
            sql += " AND product=?"
            params.append(product)
        sql += " ORDER BY product, key"
        with self._lock:
            return [
                self._field_from_row(r)
                for r in self._conn.execute(sql, params)
            ]

    def upsert_field_def(self, field: FieldDefinition) -> FieldDefinition:
        validated = validate_field_definition(field)
        prior = next(
            (
                f
                for f in self.list_field_defs(
                    validated.org_id, product=validated.product
                )
                if f.key == validated.key
            ),
            None,
        )
        if prior is not None:
            validated = validated.model_copy(
                update={"created_at": prior.created_at}
            ).stamp()
        with self._lock:
            self._conn.execute(
                "INSERT INTO artifact_fields"
                "(org_id, product, key, label, field_type, options,"
                " required, description, created_at, updated_at)"
                " VALUES(?,?,?,?,?,?,?,?,?,?)"
                " ON CONFLICT(org_id, product, key) DO UPDATE SET"
                " label=excluded.label, field_type=excluded.field_type,"
                " options=excluded.options, required=excluded.required,"
                " description=excluded.description,"
                " updated_at=excluded.updated_at",
                (
                    validated.org_id,
                    validated.product,
                    validated.key,
                    validated.label,
                    validated.field_type,
                    json.dumps(validated.options),
                    int(validated.required),
                    validated.description,
                    validated.created_at,
                    validated.updated_at,
                ),
            )
        return validated

    def delete_field_def(
        self, org_id: str, product: str, key: str
    ) -> bool:
        with self._lock:
            cur = self._conn.execute(
                "DELETE FROM artifact_fields"
                " WHERE org_id=? AND product=? AND key=?",
                (org_id, product, key),
            )
            return cur.rowcount > 0


def artifact_store_for_path(
    store_path: Path | str | None = None,
    backend: str = "file",
) -> ArtifactStore:
    """Build an artifact store for a backend/path pair."""
    from .tenancy import BACKEND_FILE, BACKEND_POSTGRES, BACKEND_SQLITE

    if backend == BACKEND_FILE:
        path = Path(store_path) if store_path else DEFAULT_ARTIFACT_PATH
        return FileArtifactStore(path)
    if backend == BACKEND_SQLITE:
        path = Path(store_path) if store_path else DEFAULT_SQLITE_PATH
        return SQLiteArtifactStore(path)
    if backend == BACKEND_POSTGRES:
        from .pg_artifacts import PostgresArtifactStore

        dsn = str(store_path) if store_path else ""
        return PostgresArtifactStore(dsn)
    raise ArtifactStoreError(f"unknown artifact backend: {backend}")


def default_artifact_store(
    env: dict[str, str] | None = None,
) -> ArtifactStore | None:
    """Resolve the configured artifact store, or ``None``.

    Enabled whenever the org registry is configured or an explicit
    ``PMCURSOR_ARTIFACT_STORE``/``PMCURSOR_ARTIFACT_BACKEND`` is set —
    artifacts ride the tenancy floor, so a deployment with orgs gets them
    by default; a bare single-user server gets ``None`` and artifact
    endpoints report the feature unconfigured.
    """
    import os

    from .tenancy import (
        BACKEND_FILE,
        BACKEND_POSTGRES,
        BACKEND_SQLITE,
        ENV_ORG_BACKEND,
        ENV_ORG_STORE,
        ENV_PG_DSN,
    )

    e = os.environ if env is None else env
    backend = (e.get(ENV_ARTIFACT_BACKEND) or e.get(ENV_ORG_BACKEND) or "").strip()
    path = (e.get(ENV_ARTIFACT_STORE) or "").strip()
    org_store = (e.get(ENV_ORG_STORE) or "").strip()

    if backend == BACKEND_POSTGRES:
        dsn = path or org_store or (e.get(ENV_PG_DSN) or "").strip()
        if not dsn:
            return None
        from .pg_artifacts import PostgresArtifactStore

        return PostgresArtifactStore(dsn)
    if backend == BACKEND_SQLITE:
        target = Path(path) if path else DEFAULT_SQLITE_PATH
        return SQLiteArtifactStore(target)
    if backend == BACKEND_FILE or org_store or path:
        target = Path(path) if path else DEFAULT_ARTIFACT_PATH
        return FileArtifactStore(target)
    return None


LinkFreshnessStatus = Literal[
    "verified", "stale", "inferred", "unverifiable", "unknown"
]


class LinkFreshness(BaseModel):
    """One link's re-validation result.

    ``verified`` — still resolves. ``stale`` — was verified, now fails
    (the ref moved or vanished). ``inferred`` — never stamped.
    ``unverifiable`` — external refs can't be re-checked.
    ``unknown`` — needs a repo context the caller didn't supply.
    """

    link: EvidenceLink
    status: LinkFreshnessStatus
    detail: str = ""


def check_link_freshness(
    store: ArtifactStore,
    org_id: str,
    link: EvidenceLink,
    *,
    repo_map: RepoMap | None = None,
    repo_root: Path | None = None,
) -> LinkFreshness:
    """Re-validate a stored link without mutating it.

    ``verified_at`` is a point-in-time stamp, not a subscription — this
    reports whether the claim still holds *now*; the stamp is never
    cleared or re-dated automatically.
    """
    if link.verified_at is None:
        return LinkFreshness(
            link=link, status="inferred", detail="never verified"
        )
    if link.kind == "external":
        return LinkFreshness(
            link=link, status="unverifiable", detail="external ref"
        )
    if link.kind in {"contract", "telemetry"} and (
        repo_map is None or repo_root is None
    ):
        return LinkFreshness(
            link=link,
            status="unknown",
            detail="repo_root required to re-check",
        )
    try:
        verify_evidence_link(
            store, org_id, link, repo_map=repo_map, repo_root=repo_root
        )
    except ArtifactStoreError as exc:
        return LinkFreshness(
            link=link, status="stale", detail=str(exc)
        )
    return LinkFreshness(link=link, status="verified")
