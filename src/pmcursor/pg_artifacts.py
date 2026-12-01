"""PostgreSQL-backed artifact store for replicated deployments.

Selected by ``PMCURSOR_ARTIFACT_BACKEND=postgres`` (or inherited from
``PMCURSOR_ORG_BACKEND=postgres``) so artifacts share the same durability
and multi-replica story as the org registry. The DSN comes from
``PMCURSOR_ARTIFACT_STORE``, ``PMCURSOR_ORG_STORE``, or ``PMCURSOR_PG_DSN``
— typically the same database as the org store, in sibling tables.

Requires ``psycopg`` (install ``pmcursor[postgres]``); the guarded import
surfaces as an :class:`ArtifactStoreError` only when the backend is
actually selected. Multi-statement mutations run inside
``conn.transaction()`` — under autocommit psycopg does not track raw
BEGIN, and manual BEGIN/ROLLBACK wedges the connection.
"""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any

from .artifacts import (
    Artifact,
    ArtifactKind,
    ArtifactStoreError,
    EvidenceLink,
    _new_artifact_id,
    _validate_attrs_for_product,
)
from .fields import (
    FieldDefinition,
    validate_field_definition,
)
from .pg_tenancy import _redact_dsn
from .tenancy import _utcnow

try:
    import psycopg
except ImportError:  # pragma: no cover - exercised via monkeypatched test
    psycopg = None  # type: ignore[assignment]

_CONNECT_TIMEOUT_SECONDS = 10

_SCHEMA = """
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
    required BOOLEAN NOT NULL DEFAULT FALSE,
    description TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL DEFAULT '',
    PRIMARY KEY(org_id, product, key)
);
"""


class PostgresArtifactStore:
    """Artifact store on PostgreSQL — same DSN family as the org store."""

    def __init__(self, dsn: str) -> None:
        if psycopg is None:
            raise ArtifactStoreError(
                "postgres artifact backend requires psycopg"
                " (install pmcursor[postgres])"
            )
        if not dsn:
            raise ArtifactStoreError("postgres artifact backend requires a DSN")
        self._dsn = dsn
        self._display_path = Path(_redact_dsn(dsn))
        self._lock = threading.RLock()
        self._conn: Any
        self._connect()
        with self._conn.transaction():
            self._conn.execute(_SCHEMA)

    @property
    def store_path(self) -> Path:
        """DSN with credentials redacted — safe for status surfaces."""
        return self._display_path

    def _connect(self) -> None:
        conn = psycopg.connect(
            self._dsn, autocommit=True, connect_timeout=_CONNECT_TIMEOUT_SECONDS
        )
        self._conn = conn

    def _ensure_conn(self) -> None:
        """Transparently replace a dead connection.

        Long-running API replicas can outlive a Postgres restart; a dead
        connection is replaced rather than failing every call.
        """
        if self._conn is None or self._conn.closed or self._conn.broken:
            self._connect()

    def _fetchone(self, sql: str, params: tuple[Any, ...] = ()) -> Any:
        with self._lock:
            self._ensure_conn()
            return self._conn.execute(sql, params).fetchone()

    def _fetchall(self, sql: str, params: tuple[Any, ...] = ()) -> list[Any]:
        with self._lock:
            self._ensure_conn()
            return list(self._conn.execute(sql, params))

    def verify(self) -> None:
        try:
            self._fetchone("SELECT 1")
        except Exception as exc:
            raise ArtifactStoreError(
                f"postgres artifact store probe failed: {exc}"
            ) from exc

    def _links_for(self, org_id: str, artifact_id: str) -> list[Any]:
        return self._fetchall(
            "SELECT link_kind, ref, note, verified_at, position"
            " FROM artifact_links WHERE org_id=%s AND artifact_id=%s"
            " ORDER BY position",
            (org_id, artifact_id),
        )

    def _artifact_from_rows(self, row: Any, links: list[Any]) -> Artifact:
        try:
            attrs = json.loads(row[6] or "{}")
        except json.JSONDecodeError:
            attrs = {}
        return Artifact(
            artifact_id=row[1],
            org_id=row[0],
            kind=row[2],
            title=row[3],
            body=row[4],
            product=row[5],
            attrs=attrs,
            links=[
                EvidenceLink(
                    kind=l[0],
                    ref=l[1],
                    note=l[2],
                    verified_at=l[3],
                )
                for l in links
            ],
            created_at=row[7],
            updated_at=row[8],
            created_by=row[9],
        )

    def list_artifacts(
        self,
        org_id: str,
        *,
        kind: str | None = None,
        product: str | None = None,
    ) -> list[Artifact]:
        sql = (
            "SELECT org_id, artifact_id, kind, title, body, product, attrs,"
            " created_at, updated_at, created_by FROM artifacts WHERE org_id=%s"
        )
        params: list[Any] = [org_id]
        if kind is not None:
            sql += " AND kind=%s"
            params.append(kind)
        if product is not None:
            sql += " AND product=%s"
            params.append(product)
        sql += " ORDER BY created_at, artifact_id"
        rows = self._fetchall(sql, tuple(params))
        return [
            self._artifact_from_rows(r, self._links_for(r[0], r[1]))
            for r in rows
        ]

    def get_artifact(self, org_id: str, artifact_id: str) -> Artifact | None:
        row = self._fetchone(
            "SELECT org_id, artifact_id, kind, title, body, product, attrs,"
            " created_at, updated_at, created_by FROM artifacts"
            " WHERE org_id=%s AND artifact_id=%s",
            (org_id, artifact_id),
        )
        if row is None:
            return None
        return self._artifact_from_rows(row, self._links_for(org_id, artifact_id))

    def _insert_links(
        self, conn: Any, org_id: str, artifact_id: str, links: list[EvidenceLink]
    ) -> None:
        for pos, link in enumerate(links):
            conn.execute(
                "INSERT INTO artifact_links"
                "(org_id, artifact_id, link_kind, ref, note, verified_at,"
                " position) VALUES(%s,%s,%s,%s,%s,%s,%s)",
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
            self._ensure_conn()
            with self._conn.transaction():
                self._conn.execute(
                    "INSERT INTO artifacts"
                    "(org_id, artifact_id, kind, title, body, product,"
                    " attrs, created_at, updated_at, created_by)"
                    " VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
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
                self._insert_links(self._conn, org_id, art.artifact_id, art.links)
            return art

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
        sets: list[str] = ["updated_at=%s"]
        params: list[Any] = [_utcnow()]
        if title is not None:
            sets.append("title=%s")
            params.append(title)
        if body is not None:
            sets.append("body=%s")
            params.append(body)
        if product is not None:
            sets.append("product=%s")
            params.append(product)
        with self._lock:
            self._ensure_conn()
            with self._conn.transaction():
                if product is not None or attrs is not None:
                    # Lock the row so a concurrent attrs write cannot
                    # slip between validation and the UPDATE.
                    row = self._conn.execute(
                        "SELECT product, attrs FROM artifacts"
                        " WHERE org_id=%s AND artifact_id=%s FOR UPDATE",
                        (org_id, artifact_id),
                    ).fetchone()
                    if row is None:
                        return None
                    target_product = (
                        product if product is not None else str(row[0])
                    )
                    # A product move re-validates retained attrs against
                    # the destination product's contract even when attrs
                    # is unset.
                    check_attrs = (
                        attrs
                        if attrs is not None
                        else json.loads(str(row[1]))
                    )
                    _validate_attrs_for_product(
                        self.list_field_defs(org_id),
                        target_product,
                        check_attrs,
                        enforce_required=False,
                    )
                if attrs is not None:
                    sets.append("attrs=%s")
                    params.append(json.dumps(attrs, sort_keys=True))
                params.extend([org_id, artifact_id])
                cur = self._conn.execute(
                    f"UPDATE artifacts SET {', '.join(sets)}"  # noqa: S608
                    " WHERE org_id=%s AND artifact_id=%s",  # `sets` holds literal column names only; all values are bound params
                    tuple(params),
                )
                if cur.rowcount == 0:
                    return None
        return self.get_artifact(org_id, artifact_id)

    def add_link(
        self, org_id: str, artifact_id: str, link: EvidenceLink
    ) -> Artifact | None:
        with self._lock:
            self._ensure_conn()
            with self._conn.transaction():
                row = self._conn.execute(
                    "SELECT artifact_id FROM artifacts"
                    " WHERE org_id=%s AND artifact_id=%s FOR UPDATE",
                    (org_id, artifact_id),
                ).fetchone()
                if row is None:
                    return None
                self._conn.execute(
                    "DELETE FROM artifact_links"
                    " WHERE org_id=%s AND artifact_id=%s AND link_kind=%s"
                    " AND ref=%s",
                    (org_id, artifact_id, link.kind, link.ref),
                )
                pos = self._conn.execute(
                    "SELECT COALESCE(MAX(position)+1, 0) FROM artifact_links"
                    " WHERE org_id=%s AND artifact_id=%s",
                    (org_id, artifact_id),
                ).fetchone()[0]
                self._conn.execute(
                    "INSERT INTO artifact_links"
                    "(org_id, artifact_id, link_kind, ref, note, verified_at,"
                    " position) VALUES(%s,%s,%s,%s,%s,%s,%s)",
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
                    "UPDATE artifacts SET updated_at=%s"
                    " WHERE org_id=%s AND artifact_id=%s",
                    (_utcnow(), org_id, artifact_id),
                )
        return self.get_artifact(org_id, artifact_id)

    def remove_link(
        self, org_id: str, artifact_id: str, kind: str, ref: str
    ) -> Artifact | None:
        with self._lock:
            self._ensure_conn()
            with self._conn.transaction():
                self._conn.execute(
                    "DELETE FROM artifact_links"
                    " WHERE org_id=%s AND artifact_id=%s AND link_kind=%s"
                    " AND ref=%s",
                    (org_id, artifact_id, kind, ref),
                )
                self._conn.execute(
                    "UPDATE artifacts SET updated_at=%s"
                    " WHERE org_id=%s AND artifact_id=%s",
                    (_utcnow(), org_id, artifact_id),
                )
        return self.get_artifact(org_id, artifact_id)

    def delete_artifact(self, org_id: str, artifact_id: str) -> bool:
        with self._lock:
            self._ensure_conn()
            cur = self._conn.execute(
                "DELETE FROM artifacts WHERE org_id=%s AND artifact_id=%s",
                (org_id, artifact_id),
            )
            return bool(cur.rowcount > 0)

    @staticmethod
    def _field_from_row(row: Any) -> FieldDefinition:
        try:
            options = json.loads(row[5] or "[]")
        except json.JSONDecodeError:
            options = []
        return FieldDefinition(
            org_id=row[0],
            product=row[1],
            key=row[2],
            label=row[3],
            field_type=row[4],
            options=options,
            required=bool(row[6]),
            description=row[7],
            created_at=row[8],
            updated_at=row[9],
        )

    def list_field_defs(
        self, org_id: str, *, product: str | None = None
    ) -> list[FieldDefinition]:
        sql = (
            "SELECT org_id, product, key, label, field_type, options,"
            " required, description, created_at, updated_at"
            " FROM artifact_fields WHERE org_id=%s"
        )
        params: list[Any] = [org_id]
        if product is not None:
            sql += " AND product=%s"
            params.append(product)
        sql += " ORDER BY product, key"
        return [self._field_from_row(r) for r in self._fetchall(sql, tuple(params))]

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
            self._ensure_conn()
            self._conn.execute(
                "INSERT INTO artifact_fields"
                "(org_id, product, key, label, field_type, options,"
                " required, description, created_at, updated_at)"
                " VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)"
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
                    validated.required,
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
            self._ensure_conn()
            cur = self._conn.execute(
                "DELETE FROM artifact_fields"
                " WHERE org_id=%s AND product=%s AND key=%s",
                (org_id, product, key),
            )
            return bool(cur.rowcount > 0)

    def close(self) -> None:
        """Close the connection (test teardown; not part of the protocol)."""
        with self._lock:
            if self._conn is not None and not self._conn.closed:
                self._conn.close()
