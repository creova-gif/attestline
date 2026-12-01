"""PostgreSQL-backed org registry for the PMCursor team layer.

Selected by ``PMCURSOR_ORG_BACKEND=postgres`` for deployments that need a
shared, concurrent org store beyond what a single SQLite file provides —
multiple API replicas, or orgs shared across services. The connection string
comes from ``PMCURSOR_ORG_STORE`` (which may hold either a file path or a
``postgresql://`` DSN depending on backend) or the dedicated
``PMCURSOR_PG_DSN`` when only Postgres config should live in the environment.

This backend is an optional extra: it requires ``psycopg`` (install
``pmcursor[postgres]``). Everything else in the package stays dependency-free
— the import below is guarded at module top level and surfaces as an
``OrgRegistryError`` only when the postgres backend is actually selected.

Multi-writer safety mirrors :class:`SQLiteOrgRegistry`: every multi-statement
mutation runs inside ``conn.transaction()`` (BEGIN/COMMIT with automatic
rollback on error — under autocommit psycopg's ``in_transaction`` does not
track raw BEGIN, so manual BEGIN/ROLLBACK wedges the connection), and
per-org mutations take ``SELECT ... FOR UPDATE`` on the org row so
concurrent swaps on the same org serialize. Key resolution is a single
indexed lookup, identical in shape to the SQLite backend.
"""

from __future__ import annotations

import hmac
import logging
import threading
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit, urlunsplit

from .tenancy import (
    Org,
    OrgApiKey,
    OrgRegistryError,
    OrgRole,
    OrgSSOMember,
    _hash_secret,
    _new_key_record,
    _normalize_github_slug,
    _parse_key,
    _resolve_org_id,
    _usage_period,
    _utcnow,
)

try:
    import psycopg
    import psycopg.errors
except ImportError:  # pragma: no cover - exercised via monkeypatched test
    psycopg = None  # type: ignore[assignment]

logger = logging.getLogger("pmcursor.audit")

_CONNECT_TIMEOUT_SECONDS = 10


def _redact_dsn(dsn: str) -> str:
    """Strip the password from a DSN for logs and ``store_path`` display.

    Handles both URI form (``postgresql://user:pw@host/db``) and libpq
    keyword form (``host=.. password=..``). Anything unrecognized returns
    unchanged — it carries no credential to leak.
    """
    if "://" in dsn:
        parts = urlsplit(dsn)
        if parts.password is None:
            if "password=" not in parts.query:
                return dsn
            query = "&".join(
                "password=***" if tok.startswith("password=") else tok
                for tok in parts.query.split("&")
            )
            return urlunsplit(
                (parts.scheme, parts.netloc, parts.path, query, parts.fragment)
            )
        host = parts.hostname or ""
        if parts.port is not None:
            host = f"{host}:{parts.port}"
        netloc = f"{parts.username or ''}:***@{host}"
        query = "&".join(
            "password=***" if tok.startswith("password=") else tok
            for tok in parts.query.split("&")
        )
        return urlunsplit(
            (parts.scheme, netloc, parts.path, query, parts.fragment)
        )
    if "password=" in dsn:
        return " ".join(
            "password=***" if tok.startswith("password=") else tok
            for tok in dsn.split()
        )
    return dsn


def _is_unique_violation(exc: BaseException) -> bool:
    """True for PostgreSQL unique-constraint violations (SQLSTATE 23505)."""
    return "23505" in (getattr(exc, "sqlstate", "") or "")


class PostgresOrgStore:
    """PostgreSQL-backed registry of organizations and their API keys.

    Safe for multi-replica deployments: mutations run in transactions and
    take ``FOR UPDATE`` row locks on the mutated org, and key resolution is
    an indexed lookup rather than a scan. The schema is created idempotently
    on connect. Implements the :class:`OrgStore` protocol.
    """

    _SCHEMA_STATEMENTS = (
        """
        CREATE TABLE IF NOT EXISTS orgs(
            org_id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            created_at TEXT NOT NULL,
            usage_period TEXT NOT NULL DEFAULT '',
            usage_count INTEGER NOT NULL DEFAULT 0,
            monthly_request_quota INTEGER NOT NULL DEFAULT 0,
            plan TEXT NOT NULL DEFAULT 'community',
            stripe_customer_id TEXT NOT NULL DEFAULT '',
            stripe_subscription_id TEXT NOT NULL DEFAULT '',
            plan_status TEXT NOT NULL DEFAULT '',
            cancel_at_period_end BOOLEAN NOT NULL DEFAULT FALSE
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS org_keys(
            seq BIGINT GENERATED ALWAYS AS IDENTITY,
            key_id TEXT PRIMARY KEY,
            org_id TEXT NOT NULL REFERENCES orgs(org_id),
            key_hash TEXT NOT NULL,
            label TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            last_used_at TEXT,
            revoked BOOLEAN NOT NULL DEFAULT FALSE,
            role TEXT NOT NULL DEFAULT 'member'
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS org_roots(
            seq BIGINT GENERATED ALWAYS AS IDENTITY,
            org_id TEXT NOT NULL REFERENCES orgs(org_id),
            root TEXT NOT NULL,
            PRIMARY KEY (org_id, root)
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS org_github_orgs(
            seq BIGINT GENERATED ALWAYS AS IDENTITY,
            org_id TEXT NOT NULL REFERENCES orgs(org_id),
            slug TEXT NOT NULL,
            PRIMARY KEY (org_id, slug)
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS sso_members(
            org_id TEXT NOT NULL REFERENCES orgs(org_id),
            subject TEXT NOT NULL,
            first_seen_at TEXT NOT NULL,
            last_seen_at TEXT NOT NULL,
            sign_in_count INTEGER NOT NULL DEFAULT 1,
            PRIMARY KEY (org_id, subject)
        )
        """,
        """
        CREATE INDEX IF NOT EXISTS idx_org_github_orgs_slug
            ON org_github_orgs(slug)
        """,
        """
        CREATE INDEX IF NOT EXISTS idx_org_keys_org
            ON org_keys(org_id)
        """,
    )

    def __init__(self, dsn: str) -> None:
        if psycopg is None:
            raise OrgRegistryError(
                "PMCURSOR_ORG_BACKEND=postgres requires psycopg; "
                "install with: pip install 'pmcursor[postgres]'"
            )
        if not dsn.strip():
            raise OrgRegistryError(
                "postgres backend selected but no DSN configured: "
                "set PMCURSOR_ORG_STORE or PMCURSOR_PG_DSN to a "
                "postgresql:// connection string"
            )
        self._dsn = dsn.strip()
        self._lock = threading.RLock()
        self._conn: Any
        self._connect()
        try:
            with self._conn.transaction():
                for statement in self._SCHEMA_STATEMENTS:
                    self._conn.execute(statement)
                # Upgrade-in-place: CREATE IF NOT EXISTS skips existing
                # tables, so columns added after a store was created need
                # idempotent ALTERs.
                for column, ddl in (
                    ("usage_period", "TEXT NOT NULL DEFAULT ''"),
                    ("usage_count", "INTEGER NOT NULL DEFAULT 0"),
                    ("monthly_request_quota", "INTEGER NOT NULL DEFAULT 0"),
                    ("plan", "TEXT NOT NULL DEFAULT 'community'"),
                    ("stripe_customer_id", "TEXT NOT NULL DEFAULT ''"),
                    (
                        "stripe_subscription_id",
                        "TEXT NOT NULL DEFAULT ''",
                    ),
                    ("plan_status", "TEXT NOT NULL DEFAULT ''"),
                    (
                        "cancel_at_period_end",
                        "BOOLEAN NOT NULL DEFAULT FALSE",
                    ),
                ):
                    self._conn.execute(
                        f"ALTER TABLE orgs ADD COLUMN IF NOT EXISTS"
                        f" {column} {ddl}"
                    )
        except Exception as exc:
            raise OrgRegistryError(
                f"org store schema init failed: {exc}"
            ) from exc

    def _connect(self) -> None:
        for attempt in range(3):
            try:
                self._conn = psycopg.connect(
                    self._dsn,
                    autocommit=True,
                    connect_timeout=_CONNECT_TIMEOUT_SECONDS,
                )
                return
            except Exception as exc:
                if attempt == 2:
                    raise OrgRegistryError(
                        f"org store connect failed: {exc}"
                    ) from exc
                time.sleep(0.1 * (attempt + 1))

    def _ensure_conn(self) -> None:
        """Reconnect if the connection was closed or broken.

        Long-running API replicas can outlive a Postgres restart; a dead
        connection is transparently replaced rather than failing every call.
        """
        if self._conn is None or self._conn.closed or self._conn.broken:
            self._connect()

    @property
    def store_path(self) -> Path:
        """Registry identity for logs — the DSN with the password redacted."""
        return Path(_redact_dsn(self._dsn))

    def _fetchone(self, sql: str, params: tuple[Any, ...] = ()) -> Any:
        try:
            return self._conn.execute(sql, params).fetchone()
        except Exception as exc:
            raise OrgRegistryError(
                f"org store read failed: {exc}"
            ) from exc

    def _fetchall(self, sql: str, params: tuple[Any, ...] = ()) -> list[Any]:
        try:
            return list(self._conn.execute(sql, params).fetchall())
        except Exception as exc:
            raise OrgRegistryError(
                f"org store read failed: {exc}"
            ) from exc

    def verify(self) -> None:
        """Probe store integrity: connectivity plus all four tables present."""
        with self._lock:
            self._ensure_conn()
            row = self._fetchone("SELECT 1")
            if row is None or row[0] != 1:
                raise OrgRegistryError("org store connectivity check failed")
            missing = [
                table
                for table in (
                    "orgs",
                    "org_keys",
                    "org_roots",
                    "org_github_orgs",
                    "sso_members",
                )
                if self._fetchone(
                    "SELECT 1 FROM information_schema.tables"
                    " WHERE table_schema = 'public' AND table_name = %s",
                    (table,),
                )
                is None
            ]
            if missing:
                raise OrgRegistryError(
                    f"org store missing tables: {', '.join(missing)}"
                )

    def _org_from_rows(self, org_row: tuple[str, str, str]) -> Org:
        org_id, name, created_at = org_row
        keys = [
            OrgApiKey(
                key_id=key_id,
                key_hash=key_hash,
                label=label,
                created_at=k_created,
                last_used_at=last_used,
                revoked=bool(revoked),
                role="admin" if role == "admin" else "member",
            )
            for key_id, key_hash, label, k_created, last_used, revoked, role in self._fetchall(
                "SELECT key_id, key_hash, label, created_at, last_used_at,"
                " revoked, role FROM org_keys WHERE org_id = %s ORDER BY seq",
                (org_id,),
            )
        ]
        roots = [
            row[0]
            for row in self._fetchall(
                "SELECT root FROM org_roots WHERE org_id = %s ORDER BY seq",
                (org_id,),
            )
        ]
        github_orgs = [
            row[0]
            for row in self._fetchall(
                "SELECT slug FROM org_github_orgs WHERE org_id = %s ORDER BY seq",
                (org_id,),
            )
        ]
        sso_members = [
            OrgSSOMember(
                subject=row[0],
                first_seen_at=row[1],
                last_seen_at=row[2],
                sign_in_count=row[3],
            )
            for row in self._fetchall(
                "SELECT subject, first_seen_at, last_seen_at, sign_in_count"
                " FROM sso_members WHERE org_id = %s ORDER BY subject",
                (org_id,),
            )
        ]
        usage = self._fetchone(
            "SELECT usage_period, usage_count, monthly_request_quota, plan,"
            " stripe_customer_id, stripe_subscription_id, plan_status,"
            " cancel_at_period_end"
            " FROM orgs WHERE org_id = %s",
            (org_id,),
        )
        return Org(
            org_id=org_id,
            name=name,
            created_at=created_at,
            keys=keys,
            workspace_roots=roots,
            github_orgs=github_orgs,
            sso_members=sso_members,
            usage_period="" if usage is None else str(usage[0]),
            usage_count=0 if usage is None else int(usage[1]),
            monthly_request_quota=0 if usage is None else int(usage[2]),
            plan="community" if usage is None or usage[3] is None else str(usage[3]),
            stripe_customer_id=(
                "" if usage is None else str(usage[4] or "")
            ),
            stripe_subscription_id=(
                "" if usage is None else str(usage[5] or "")
            ),
            plan_status="" if usage is None else str(usage[6] or ""),
            cancel_at_period_end=(
                False if usage is None else bool(usage[7])
            ),
        )

    def _require_org(self, org_id: str) -> tuple[str, str, str]:
        row = self._fetchone(
            "SELECT org_id, name, created_at FROM orgs WHERE org_id = %s",
            (org_id,),
        )
        if row is None:
            raise OrgRegistryError(f"org {org_id!r} does not exist")
        return row[0], row[1], row[2]

    def _require_locked_org(self, org_id: str) -> None:
        """Existence check + row lock inside the current transaction."""
        row = self._conn.execute(
            "SELECT org_id FROM orgs WHERE org_id = %s FOR UPDATE", (org_id,)
        ).fetchone()
        if row is None:
            raise OrgRegistryError(f"org {org_id!r} does not exist")

    def list_orgs(self) -> list[Org]:
        with self._lock:
            self._ensure_conn()
            return [
                self._org_from_rows(row)
                for row in self._fetchall(
                    "SELECT org_id, name, created_at FROM orgs ORDER BY org_id"
                )
            ]

    def get_org(self, org_id: str) -> Org | None:
        with self._lock:
            self._ensure_conn()
            row = self._fetchone(
                "SELECT org_id, name, created_at FROM orgs WHERE org_id = %s",
                (org_id,),
            )
            return None if row is None else self._org_from_rows(row)

    def import_org(self, org: Org) -> None:
        """Insert a fully-formed org, preserving key hashes (backend migration)."""
        with self._lock:
            self._ensure_conn()
            try:
                with self._conn.transaction():
                    self._conn.execute(
                        "INSERT INTO orgs(org_id, name, created_at,"
                        " usage_period, usage_count, monthly_request_quota,"
                        " plan, stripe_customer_id,"
                        " stripe_subscription_id, plan_status,"
                        " cancel_at_period_end)"
                        " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s,"
                        " %s)",
                        (
                            org.org_id,
                            org.name,
                            org.created_at,
                            org.usage_period,
                            org.usage_count,
                            org.monthly_request_quota,
                            org.plan,
                            org.stripe_customer_id,
                            org.stripe_subscription_id,
                            org.plan_status,
                            org.cancel_at_period_end,
                        ),
                    )
                    for key in org.keys:
                        self._conn.execute(
                            "INSERT INTO org_keys"
                            "(key_id, org_id, key_hash, label, created_at,"
                            " last_used_at, revoked, role)"
                            " VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                            (
                                key.key_id,
                                org.org_id,
                                key.key_hash,
                                key.label,
                                key.created_at,
                                key.last_used_at,
                                key.revoked,
                                key.role,
                            ),
                        )
                    for root in org.workspace_roots:
                        self._conn.execute(
                            "INSERT INTO org_roots(org_id, root)"
                            " VALUES (%s, %s)",
                            (org.org_id, root),
                        )
                    for slug in org.github_orgs:
                        self._conn.execute(
                            "INSERT INTO org_github_orgs(org_id, slug)"
                            " VALUES (%s, %s)",
                            (org.org_id, slug),
                        )
                    for member in org.sso_members:
                        self._conn.execute(
                            "INSERT INTO sso_members"
                            "(org_id, subject, first_seen_at, last_seen_at,"
                            " sign_in_count) VALUES (%s, %s, %s, %s, %s)",
                            (
                                org.org_id,
                                member.subject,
                                member.first_seen_at,
                                member.last_seen_at,
                                member.sign_in_count,
                            ),
                        )
            except Exception as exc:
                if _is_unique_violation(exc):
                    raise OrgRegistryError(
                        f"org {org.org_id!r} already exists"
                    ) from exc
                raise OrgRegistryError(f"import_org failed: {exc}") from exc

    def create_org(self, name: str, org_id: str | None = None) -> tuple[Org, str]:
        """Create an org and return it with its first plaintext API key."""
        resolved_id = _resolve_org_id(name, org_id)
        record, plaintext = _new_key_record("initial", role="admin")
        with self._lock:
            self._ensure_conn()
            try:
                with self._conn.transaction():
                    self._conn.execute(
                        "INSERT INTO orgs(org_id, name, created_at)"
                        " VALUES (%s, %s, %s)",
                        (resolved_id, name.strip(), _utcnow()),
                    )
                    self._conn.execute(
                        "INSERT INTO org_keys"
                        "(key_id, org_id, key_hash, label, created_at, role)"
                        " VALUES (%s, %s, %s, %s, %s, %s)",
                        (
                            record.key_id,
                            resolved_id,
                            record.key_hash,
                            record.label,
                            record.created_at,
                            record.role,
                        ),
                    )
            except Exception as exc:
                if _is_unique_violation(exc):
                    raise OrgRegistryError(
                        f"org {resolved_id!r} already exists"
                    ) from exc
                raise OrgRegistryError(f"create_org failed: {exc}") from exc
        logger.info(
            "event=org_created org_id=%s key_id=%s role=%s",
            resolved_id,
            record.key_id,
            record.role,
        )
        org = self.get_org(resolved_id)
        if org is None:
            raise OrgRegistryError(f"org {resolved_id!r} missing after insert")
        return org, plaintext

    def issue_key(
        self, org_id: str, label: str = "", role: OrgRole = "member"
    ) -> str:
        """Issue an additional API key for an org; returns plaintext once."""
        record, plaintext = _new_key_record(label, role=role)
        with self._lock:
            self._ensure_conn()
            self._require_org(org_id)
            try:
                self._conn.execute(
                    "INSERT INTO org_keys"
                    "(key_id, org_id, key_hash, label, created_at, role)"
                    " VALUES (%s, %s, %s, %s, %s, %s)",
                    (
                        record.key_id,
                        org_id,
                        record.key_hash,
                        record.label,
                        record.created_at,
                        record.role,
                    ),
                )
            except Exception as exc:
                raise OrgRegistryError(f"issue_key failed: {exc}") from exc
        logger.info(
            "event=org_key_issued org_id=%s key_id=%s role=%s",
            org_id,
            record.key_id,
            record.role,
        )
        return plaintext

    def add_workspace_root(self, org_id: str, root: str) -> Org:
        """Grant an org access to a repo root path (stored resolved)."""
        resolved = str(Path(root).expanduser().resolve())
        with self._lock:
            self._ensure_conn()
            self._require_org(org_id)
            try:
                cursor = self._conn.execute(
                    "INSERT INTO org_roots(org_id, root) VALUES (%s, %s)"
                    " ON CONFLICT DO NOTHING",
                    (org_id, resolved),
                )
            except Exception as exc:
                raise OrgRegistryError(
                    f"add_workspace_root failed: {exc}"
                ) from exc
            if cursor.rowcount == 0:
                org = self.get_org(org_id)
                if org is None:
                    raise OrgRegistryError(f"org {org_id!r} does not exist")
                return org
        logger.info(
            "event=org_roots_updated org_id=%s action=add root=%s", org_id, resolved
        )
        org = self.get_org(org_id)
        if org is None:
            raise OrgRegistryError(f"org {org_id!r} does not exist")
        return org

    def remove_workspace_root(self, org_id: str, root: str) -> Org:
        """Revoke an org's access to a repo root path."""
        resolved = str(Path(root).expanduser().resolve())
        with self._lock:
            self._ensure_conn()
            self._require_org(org_id)
            try:
                cursor = self._conn.execute(
                    "DELETE FROM org_roots WHERE org_id = %s AND root = %s",
                    (org_id, resolved),
                )
            except Exception as exc:
                raise OrgRegistryError(
                    f"remove_workspace_root failed: {exc}"
                ) from exc
            if cursor.rowcount == 0:
                raise OrgRegistryError(
                    f"org {org_id!r} has no workspace root {resolved!r}"
                )
        logger.info(
            "event=org_roots_updated org_id=%s action=remove root=%s", org_id, resolved
        )
        org = self.get_org(org_id)
        if org is None:
            raise OrgRegistryError(f"org {org_id!r} does not exist")
        return org

    def set_workspace_roots(self, org_id: str, roots: list[str]) -> Org:
        """Atomically replace an org's workspace-root list in one transaction.

        Wanted roots are resolved once and swapped in wholesale under a row
        lock on the org, so concurrent replacements cannot interleave and
        stored roots are never re-resolved — a stored path that has since
        become a symlink elsewhere is still dropped.
        """
        wanted = list(
            dict.fromkeys(
                str(Path(root).expanduser().resolve()) for root in roots
            )
        )
        with self._lock:
            self._ensure_conn()
            previous = [
                row[0]
                for row in self._fetchall(
                    "SELECT root FROM org_roots WHERE org_id = %s", (org_id,)
                )
            ]
            try:
                with self._conn.transaction():
                    self._require_locked_org(org_id)
                    self._conn.execute(
                        "DELETE FROM org_roots WHERE org_id = %s", (org_id,)
                    )
                    for root in wanted:
                        self._conn.execute(
                            "INSERT INTO org_roots(org_id, root)"
                            " VALUES (%s, %s)",
                            (org_id, root),
                        )
            except OrgRegistryError:
                raise
            except Exception as exc:
                raise OrgRegistryError(
                    f"set_workspace_roots failed: {exc}"
                ) from exc
        for root in previous:
            if root not in wanted:
                logger.info(
                    "event=org_roots_updated org_id=%s action=remove root=%s",
                    org_id,
                    root,
                )
        for root in wanted:
            if root not in previous:
                logger.info(
                    "event=org_roots_updated org_id=%s action=add root=%s",
                    org_id,
                    root,
                )
        org = self.get_org(org_id)
        if org is None:
            raise OrgRegistryError(f"org {org_id!r} does not exist")
        return org

    def set_github_orgs(self, org_id: str, slugs: list[str]) -> Org:
        """Atomically replace an org's GitHub-org SSO allowlist."""
        wanted = list(dict.fromkeys(_normalize_github_slug(s) for s in slugs))
        with self._lock:
            self._ensure_conn()
            try:
                with self._conn.transaction():
                    self._require_locked_org(org_id)
                    self._conn.execute(
                        "DELETE FROM org_github_orgs WHERE org_id = %s",
                        (org_id,),
                    )
                    for slug in wanted:
                        self._conn.execute(
                            "INSERT INTO org_github_orgs(org_id, slug)"
                            " VALUES (%s, %s)",
                            (org_id, slug),
                        )
            except OrgRegistryError:
                raise
            except Exception as exc:
                raise OrgRegistryError(
                    f"set_github_orgs failed: {exc}"
                ) from exc
        logger.info(
            "event=org_github_orgs_updated org_id=%s slugs=%s",
            org_id,
            ",".join(wanted),
        )
        org = self.get_org(org_id)
        if org is None:
            raise OrgRegistryError(f"org {org_id!r} does not exist")
        return org

    def record_sso_sign_in(self, org_id: str, subject: str) -> Org:
        """Upsert the SSO member directory entry for ``subject``."""
        now = _utcnow()
        with self._lock:
            self._ensure_conn()
            self._require_org(org_id)
            try:
                self._conn.execute(
                    "INSERT INTO sso_members"
                    "(org_id, subject, first_seen_at, last_seen_at,"
                    " sign_in_count) VALUES (%s, %s, %s, %s, 1)"
                    " ON CONFLICT(org_id, subject) DO UPDATE SET"
                    " last_seen_at = excluded.last_seen_at,"
                    " sign_in_count = sso_members.sign_in_count + 1",
                    (org_id, subject, now, now),
                )
            except Exception as exc:
                raise OrgRegistryError(
                    f"record_sso_sign_in failed: {exc}"
                ) from exc
        org = self.get_org(org_id)
        if org is None:
            raise OrgRegistryError(f"org {org_id!r} does not exist")
        return org

    def orgs_by_github_slug(self, slug: str) -> list[str]:
        """Org ids whose GitHub-org allowlist contains ``slug``."""
        needle = slug.strip().lower()
        with self._lock:
            self._ensure_conn()
            return [
                row[0]
                for row in self._fetchall(
                    "SELECT org_id FROM org_github_orgs WHERE slug = %s"
                    " ORDER BY org_id",
                    (needle,),
                )
            ]

    def set_monthly_quota(self, org_id: str, quota: int) -> Org:
        """Set the org's monthly metered-request quota (0 = unlimited)."""
        if quota < 0:
            raise OrgRegistryError("quota must be >= 0")
        with self._lock:
            self._ensure_conn()
            try:
                with self._conn.transaction():
                    self._require_locked_org(org_id)
                    self._conn.execute(
                        "UPDATE orgs SET monthly_request_quota = %s"
                        " WHERE org_id = %s",
                        (quota, org_id),
                    )
            except OrgRegistryError:
                raise
            except Exception as exc:
                raise OrgRegistryError(
                    f"set_monthly_quota failed: {exc}"
                ) from exc
        logger.info(
            "event=org_quota_updated org_id=%s quota=%d", org_id, quota
        )
        org = self.get_org(org_id)
        if org is None:
            raise OrgRegistryError(f"org {org_id!r} does not exist")
        return org

    def set_plan(self, org_id: str, plan: str) -> Org:
        """Set the org's billing plan id (validated by the billing layer)."""
        if not plan or not all(
            c in "abcdefghijklmnopqrstuvwxyz0123456789-_" for c in plan
        ):
            raise OrgRegistryError(f"invalid plan id {plan!r}")
        with self._lock:
            self._ensure_conn()
            try:
                with self._conn.transaction():
                    self._require_locked_org(org_id)
                    self._conn.execute(
                        "UPDATE orgs SET plan = %s WHERE org_id = %s",
                        (plan, org_id),
                    )
            except OrgRegistryError:
                raise
            except Exception as exc:
                raise OrgRegistryError(f"set_plan failed: {exc}") from exc
        logger.info("event=org_plan_updated org_id=%s plan=%s", org_id, plan)
        org = self.get_org(org_id)
        if org is None:
            raise OrgRegistryError(f"org {org_id!r} does not exist")
        return org

    def record_billing_state(
        self,
        org_id: str,
        *,
        plan: str,
        plan_status: str,
        stripe_customer_id: str,
        stripe_subscription_id: str,
        cancel_at_period_end: bool = False,
    ) -> Org:
        """Atomically persist plan + Stripe linkage from a billing webhook."""
        if not plan or not all(
            c in "abcdefghijklmnopqrstuvwxyz0123456789-_" for c in plan
        ):
            raise OrgRegistryError(f"invalid plan id {plan!r}")
        self._ensure_conn()
        try:
            with self._conn.transaction():
                self._conn.execute(
                    "UPDATE orgs SET plan = %s, plan_status = %s,"
                    " stripe_customer_id = %s, stripe_subscription_id = %s,"
                    " cancel_at_period_end = %s"
                    " WHERE org_id = %s",
                    (
                        plan,
                        plan_status,
                        stripe_customer_id,
                        stripe_subscription_id,
                        cancel_at_period_end,
                        org_id,
                    ),
                )
        except OrgRegistryError:
            raise
        except Exception as exc:
            raise OrgRegistryError(
                f"record_billing_state failed: {exc}"
            ) from exc
        logger.info(
            "event=org_billing_updated org_id=%s plan=%s status=%s",
            org_id,
            plan,
            plan_status,
        )
        org = self.get_org(org_id)
        if org is None:
            raise OrgRegistryError(f"org {org_id!r} does not exist")
        return org

    def _meter_request(self, org_id: str) -> int:
        # Single-statement metered-use counter: resets on the first use
        # of a new UTC month, else increments. RETURNING makes the
        # assigned slot atomic — cross-connection races can't leak a
        # competitor's count into this request's enforcement check.
        period = _usage_period()
        row = self._conn.execute(
            "UPDATE orgs SET"
            " usage_period = %s,"
            " usage_count = CASE"
            "   WHEN usage_period != %s THEN 1"
            "   ELSE usage_count + 1 END"
            " WHERE org_id = %s"
            " RETURNING usage_count",
            (period, period, org_id),
        ).fetchone()
        return int(row[0]) if row is not None else 0

    def record_metered_request(self, org_id: str) -> int:
        """Increment the org's monthly metered-request counter; returns the
        assigned slot count (0 for unknown orgs)."""
        with self._lock:
            self._ensure_conn()
            try:
                return self._meter_request(org_id)
            except Exception as exc:
                raise OrgRegistryError(
                    f"record_metered_request failed: {exc}"
                ) from exc

    def revoke_key(self, key_id: str) -> bool:
        """Revoke a key by its key id. Returns True when a key was revoked."""
        with self._lock:
            self._ensure_conn()
            try:
                cursor = self._conn.execute(
                    "UPDATE org_keys SET revoked = TRUE"
                    " WHERE key_id = %s AND revoked = FALSE",
                    (key_id,),
                )
                if cursor.rowcount == 0:
                    return False
                row = self._fetchone(
                    "SELECT org_id FROM org_keys WHERE key_id = %s", (key_id,)
                )
            except Exception as exc:
                raise OrgRegistryError(f"revoke_key failed: {exc}") from exc
        org_id = row[0] if row else ""
        logger.info("event=org_key_revoked org_id=%s key_id=%s", org_id, key_id)
        return True

    def resolve_key_metered(
        self, token: str, *, record_use: bool = True
    ) -> tuple[str | None, int]:
        """Resolve + meter; returns ``(org_id, assigned_usage_count)``.

        ``assigned_usage_count`` is the slot this request's own increment
        took in the org's monthly counter (0 when the token doesn't
        resolve or ``record_use=False``) — the race-precise value quota
        enforcement must check, not a re-read of the org.
        """
        parsed = _parse_key(token.strip())
        if parsed is None:
            return None, 0
        key_id, secret = parsed
        presented_hash = _hash_secret(secret)
        with self._lock:
            self._ensure_conn()
            row = self._fetchone(
                "SELECT org_id, key_hash, revoked FROM org_keys"
                " WHERE key_id = %s",
                (key_id,),
            )
            if row is None or row[2] or not hmac.compare_digest(row[1], presented_hash):
                return None, 0
            assigned = 0
            if record_use:
                try:
                    self._conn.execute(
                        "UPDATE org_keys SET last_used_at = %s WHERE key_id = %s",
                        (_utcnow(), key_id),
                    )
                    assigned = self._meter_request(str(row[0]))
                except Exception as exc:
                    raise OrgRegistryError(f"resolve_key failed: {exc}") from exc
            return str(row[0]), assigned

    def resolve_key(
        self, token: str, *, record_use: bool = True
    ) -> str | None:
        """Resolve a presented ``pmk_`` key to its org id, or None.

        Revoked keys never resolve. On success the key's ``last_used_at`` is
        stamped — the metering hook the SaaS layer builds on. Pass
        ``record_use=False`` for read-only lookups (e.g. rate-limit bucketing)
        that must not write the store.
        """
        return self.resolve_key_metered(token, record_use=record_use)[0]

    def close(self) -> None:
        """Close the connection (test teardown; not part of the protocol)."""
        with self._lock:
            if self._conn is not None and not self._conn.closed:
                self._conn.close()
