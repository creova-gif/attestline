"""Tests for the PostgreSQL org registry backend.

Two tiers:

- Env/selection tests always run using a stubbed ``psycopg.connect``:
  backend resolution, DSN resolution, credential redaction, and the
  missing-``psycopg`` error path.
- Integration tests run against a real PostgreSQL when
  ``PMCURSOR_TEST_PG_DSN`` is set (CI provides a service container). They
  drive the full ``OrgStore`` surface plus ``migrate_registry``.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Self

import pytest

import pmcursor.pg_tenancy as pg_mod
from pmcursor.pg_tenancy import PostgresOrgStore, _redact_dsn
from pmcursor.tenancy import (
    OrgRegistry,
    OrgRegistryError,
    SQLiteOrgRegistry,
    default_org_registry,
    migrate_registry,
    org_registry_for_path,
)

TEST_DSN_ENV = "PMCURSOR_TEST_PG_DSN"


class _FakeCursor:
    def __init__(self, rows: list[Any] | None = None) -> None:
        self._rows = rows or []
        self.rowcount = len(self._rows)

    def fetchone(self) -> Any:
        return self._rows[0] if self._rows else None

    def fetchall(self) -> list[Any]:
        return list(self._rows)


class _FakeConn:
    """Minimal psycopg-connection stand-in for selection-path tests."""

    def __init__(self) -> None:
        self.closed = False
        self.broken = False
        self.calls: list[tuple[str, tuple[Any, ...]]] = []

    def execute(self, sql: str, params: tuple[Any, ...] = ()) -> _FakeCursor:
        self.calls.append((sql, params))
        return _FakeCursor()

    def transaction(self) -> Self:
        return self

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *exc: object) -> None:
        pass

    def rollback(self) -> None:
        pass

    def close(self) -> None:
        self.closed = True


@pytest.fixture()
def fake_pg(monkeypatch: pytest.MonkeyPatch) -> _FakeConn:
    conn = _FakeConn()
    monkeypatch.setattr(
        pg_mod,
        "psycopg",
        SimpleNamespace(connect=lambda *a, **k: conn),
    )
    return conn


def _dsn() -> str:
    dsn = os.environ.get(TEST_DSN_ENV, "").strip()
    if not dsn:
        pytest.skip(f"{TEST_DSN_ENV} not set — no test Postgres available")
    return dsn


@pytest.fixture()
def pg_store() -> Iterator[PostgresOrgStore]:
    store = PostgresOrgStore(_dsn())
    yield store
    # The test DSN is dedicated; clear every table so reruns are clean.
    for table in (
        "sso_members",
        "org_github_orgs",
        "org_roots",
        "org_keys",
        "orgs",
    ):
        store._conn.execute(f"DELETE FROM {table}")
    store.close()


def test_redact_dsn_uri_and_keyword_forms() -> None:
    assert _redact_dsn("postgresql://u:secret@h:5432/db") == (
        "postgresql://u:***@h:5432/db"
    )
    assert _redact_dsn("postgresql://u@h/db") == "postgresql://u@h/db"
    assert _redact_dsn("host=h password=secret dbname=d") == (
        "host=h password=*** dbname=d"
    )
    assert _redact_dsn("host=h dbname=d") == "host=h dbname=d"
    assert _redact_dsn("postgresql://u@h/db?password=s&sslmode=require") == (
        "postgresql://u@h/db?password=***&sslmode=require"
    )
    assert _redact_dsn(
        "postgresql://u:p@h/db?password=s2"
    ) == "postgresql://u:***@h/db?password=***"


def test_postgres_backend_selected(fake_pg: _FakeConn) -> None:
    registry = org_registry_for_path(Path("postgresql://u@h/db"), "postgres")
    assert isinstance(registry, PostgresOrgStore)
    registry.close()
    # Schema init ran on the fake connection.
    assert any("CREATE TABLE" in sql for sql, _ in fake_pg.calls)


def test_postgres_missing_dsn_error(fake_pg: _FakeConn) -> None:
    with pytest.raises(OrgRegistryError, match="no DSN configured"):
        PostgresOrgStore("  ")


def test_postgres_requires_psycopg(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(pg_mod, "psycopg", None)
    with pytest.raises(OrgRegistryError, match=r"pmcursor\[postgres\]"):
        PostgresOrgStore("postgresql://u@h/db")


def test_default_org_registry_postgres_dsn_env(fake_pg: _FakeConn) -> None:
    env = {
        "PMCURSOR_ORG_BACKEND": "postgres",
        "PMCURSOR_PG_DSN": "postgresql://u@h/db",
    }
    registry = default_org_registry(env)
    assert isinstance(registry, PostgresOrgStore)
    registry.close()


def test_pg_dsn_ignored_for_file_backend(
    fake_pg: _FakeConn, tmp_path: Path
) -> None:
    store = tmp_path / "orgs.json"
    env = {
        "PMCURSOR_ORG_BACKEND": "file",
        "PMCURSOR_ORG_STORE": str(store),
        "PMCURSOR_PG_DSN": "postgresql://u@h/db",
    }
    registry = default_org_registry(env)
    assert isinstance(registry, OrgRegistry)
    # The file backend ran; the postgres fake saw nothing.
    assert not fake_pg.calls


def test_pg_dsn_alone_does_not_enable_registry() -> None:
    assert (
        default_org_registry({"PMCURSOR_PG_DSN": "postgresql://u@h/db"})
        is None
    )


def test_unknown_backend_lists_postgres(tmp_path: Path) -> None:
    with pytest.raises(OrgRegistryError, match="postgres"):
        org_registry_for_path(tmp_path / "x", "banana")


# --- Real-Postgres integration (skipped without PMCURSOR_TEST_PG_DSN) ---


def test_pg_create_resolve_revoke(pg_store: PostgresOrgStore) -> None:
    org, plaintext = pg_store.create_org("acme")
    assert org.org_id == "acme"
    assert org.keys[0].role == "admin"
    assert pg_store.resolve_key(plaintext) == "acme"

    member_key = pg_store.issue_key("acme", label="ci", role="member")
    assert pg_store.resolve_key(member_key) == "acme"

    assert pg_store.revoke_key(org.keys[0].key_id) is True
    assert pg_store.resolve_key(plaintext) is None
    assert pg_store.revoke_key(org.keys[0].key_id) is False


def test_pg_duplicate_org_rejected(pg_store: PostgresOrgStore) -> None:
    pg_store.create_org("acme")
    with pytest.raises(OrgRegistryError, match="already exists"):
        pg_store.create_org("acme")


def test_pg_workspace_roots_atomic_swap(
    pg_store: PostgresOrgStore, tmp_path: Path
) -> None:
    pg_store.create_org("acme")
    a = tmp_path / "a"
    b = tmp_path / "b"
    a.mkdir()
    b.mkdir()
    org = pg_store.set_workspace_roots("acme", [str(a), str(b)])
    assert set(org.workspace_roots) == {
        str(a.resolve()),
        str(b.resolve()),
    }
    org = pg_store.set_workspace_roots("acme", [str(b)])
    assert org.workspace_roots == [str(b.resolve())]
    org = pg_store.add_workspace_root("acme", str(a))
    assert str(a.resolve()) in org.workspace_roots
    org = pg_store.remove_workspace_root("acme", str(b))
    assert str(b.resolve()) not in org.workspace_roots
    with pytest.raises(OrgRegistryError, match="no workspace root"):
        pg_store.remove_workspace_root("acme", str(b))


def test_pg_github_orgs_allowlist(pg_store: PostgresOrgStore) -> None:
    pg_store.create_org("acme")
    pg_store.create_org("beta")
    pg_store.set_github_orgs("acme", ["Creova-GIF", "other-org"])
    pg_store.set_github_orgs("beta", ["creova-gif"])
    assert pg_store.orgs_by_github_slug("CREOVA-GIF") == ["acme", "beta"]
    org = pg_store.get_org("acme")
    assert org is not None
    assert org.github_orgs == ["creova-gif", "other-org"]


def test_pg_verify(pg_store: PostgresOrgStore) -> None:
    pg_store.verify()


def test_pg_record_sso_sign_in_upserts(pg_store: PostgresOrgStore) -> None:
    pg_store.create_org("acme")
    org = pg_store.record_sso_sign_in("acme", "octocat")
    member = org.sso_members[0]
    assert member.subject == "octocat"
    assert member.sign_in_count == 1
    assert member.first_seen_at == member.last_seen_at

    org = pg_store.record_sso_sign_in("acme", "octocat")
    member = org.sso_members[0]
    assert member.sign_in_count == 2
    assert member.last_seen_at >= member.first_seen_at

    pg_store.record_sso_sign_in("acme", "hubot")
    org = pg_store.record_sso_sign_in("acme", "octocat")
    assert [m.subject for m in org.sso_members] == ["hubot", "octocat"]
    assert org.sso_members[1].sign_in_count == 3


def test_pg_store_path_redacts_password(pg_store: PostgresOrgStore) -> None:
    display = str(pg_store.store_path)
    assert "secret" not in display


def test_pg_import_and_migrate(
    pg_store: PostgresOrgStore, tmp_path: Path
) -> None:
    source = SQLiteOrgRegistry(tmp_path / "src.db")
    org, plaintext = source.create_org("acme")
    source.add_workspace_root("acme", str(tmp_path))
    source.set_github_orgs("acme", ["src-org"])
    member = source.issue_key("acme", role="member")
    source.revoke_key(org.keys[0].key_id)

    assert migrate_registry(source, pg_store) == 1

    migrated = pg_store.get_org("acme")
    assert migrated is not None
    assert len(migrated.keys) == 2
    assert pg_store.resolve_key(member) == "acme"
    # The revoked admin key stays revoked across backends.
    assert pg_store.resolve_key(plaintext) is None
    assert migrated.workspace_roots == [str(tmp_path.resolve())]
    assert migrated.github_orgs == ["src-org"]

    with pytest.raises(OrgRegistryError, match="not empty"):
        migrate_registry(source, pg_store)


def test_pg_record_use_flag(pg_store: PostgresOrgStore) -> None:
    org, plaintext = pg_store.create_org("acme")
    assert org.keys[0].last_used_at is None
    assert pg_store.resolve_key(plaintext, record_use=False) == "acme"
    still = pg_store.get_org("acme")
    assert still is not None
    assert still.keys[0].last_used_at is None
    assert pg_store.resolve_key(plaintext) == "acme"
    stamped = pg_store.get_org("acme")
    assert stamped is not None
    assert stamped.keys[0].last_used_at is not None


def test_pg_quota_and_metering(pg_store: PostgresOrgStore) -> None:
    pg_store.create_org("Quota Org", org_id="quota-org")
    updated = pg_store.set_monthly_quota("quota-org", 42)
    assert updated.monthly_request_quota == 42

    pg_store.record_metered_request("quota-org")
    pg_store.record_metered_request("quota-org")
    org = pg_store.get_org("quota-org")
    assert org is not None
    assert org.usage_count == 2
    assert org.usage_period  # YYYY-MM set by the SQL counter

    # Unknown orgs meter silently; negative/missing-org quotas still raise.
    pg_store.record_metered_request("ghost")
    with pytest.raises(OrgRegistryError):
        pg_store.set_monthly_quota("quota-org", -1)
    with pytest.raises(OrgRegistryError):
        pg_store.set_monthly_quota("ghost", 1)

    # resolve_key meters identically to the file/sqlite backends.
    _, key = pg_store.create_org("Meter Org", org_id="meter-org")
    pg_store.resolve_key(key)
    metered = pg_store.get_org("meter-org")
    assert metered is not None and metered.usage_count == 1

    # Plan assignment round-trips through the orgs.plan column.
    planned = pg_store.set_plan("quota-org", "team")
    assert planned.plan == "team"
    assert pg_store.get_org("quota-org").plan == "team"  # type: ignore[union-attr]
    with pytest.raises(OrgRegistryError):
        pg_store.set_plan("quota-org", "Bad Plan")
    with pytest.raises(OrgRegistryError):
        pg_store.set_plan("ghost", "team")

    # Billing webhook state round-trips through the Stripe linkage columns.
    billed = pg_store.record_billing_state(
        "quota-org",
        plan="team",
        plan_status="active",
        stripe_customer_id="cus_pg",
        stripe_subscription_id="sub_pg",
        cancel_at_period_end=True,
    )
    assert billed.plan == "team"
    assert billed.plan_status == "active"
    assert billed.stripe_customer_id == "cus_pg"
    assert billed.stripe_subscription_id == "sub_pg"
    assert billed.cancel_at_period_end is True
    reloaded = pg_store.get_org("quota-org")
    assert reloaded is not None
    assert reloaded.plan_status == "active"
    assert reloaded.cancel_at_period_end is True
    with pytest.raises(OrgRegistryError):
        pg_store.record_billing_state(
            "ghost",
            plan="team",
            plan_status="active",
            stripe_customer_id="cus_x",
            stripe_subscription_id="sub_x",
        )
    pg_store.resolve_key(key, record_use=False)
    metered = pg_store.get_org("meter-org")
    assert metered is not None and metered.usage_count == 1
