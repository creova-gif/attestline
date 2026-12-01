"""Tests for the PostgreSQL artifact-store backend.

Selection-path tests run always (stubbed psycopg); integration tests run
against a real PostgreSQL when ``PMCURSOR_TEST_PG_DSN`` is set — CI
provides a service container.
"""

from __future__ import annotations

import os
from collections.abc import Iterator

import pytest

import pmcursor.pg_artifacts as pg_art
from pmcursor.artifacts import (
    ArtifactStoreError,
    EvidenceLink,
    default_artifact_store,
)
from pmcursor.pg_artifacts import PostgresArtifactStore

TEST_DSN_ENV = "PMCURSOR_TEST_PG_DSN"


def _dsn() -> str:
    dsn = os.environ.get(TEST_DSN_ENV, "")
    if not dsn:
        pytest.skip(f"{TEST_DSN_ENV} not set — no live Postgres available")
    return dsn


@pytest.fixture()
def pg_store() -> Iterator[PostgresArtifactStore]:
    store = PostgresArtifactStore(_dsn())
    yield store
    # The test DSN is dedicated; clear every table so reruns are clean.
    for table in ("artifact_links", "artifacts", "artifact_fields"):
        store._conn.execute(f"DELETE FROM {table}")
    store.close()


def test_pg_artifacts_require_dsn() -> None:
    with pytest.raises(ArtifactStoreError, match="DSN"):
        PostgresArtifactStore("")


def test_pg_artifacts_require_psycopg(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(pg_art, "psycopg", None)
    with pytest.raises(ArtifactStoreError, match="psycopg"):
        PostgresArtifactStore("postgresql://localhost/db")


def test_default_artifact_store_postgres_selection(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    built: dict[str, str] = {}

    class _Fake(PostgresArtifactStore):
        def __init__(self, dsn: str) -> None:  # skip real connect
            built["dsn"] = dsn

    monkeypatch.setattr(pg_art, "PostgresArtifactStore", _Fake)
    env = {
        "PMCURSOR_ARTIFACT_BACKEND": "postgres",
        "PMCURSOR_PG_DSN": "postgresql://u:p@h/db",
    }
    store = default_artifact_store(env)
    assert isinstance(store, _Fake)
    assert built["dsn"] == "postgresql://u:p@h/db"


# --- Real-Postgres integration (skipped without PMCURSOR_TEST_PG_DSN) ---


def test_pg_artifact_roundtrip(pg_store: PostgresArtifactStore) -> None:
    src = pg_store.create_artifact(
        "acme", "source", "Ticket cluster", attrs={"weight": "2"}
    )
    req = pg_store.create_artifact(
        "acme",
        "requirement",
        "Retry dunning",
        product="web",
        links=[
            EvidenceLink(kind="artifact", ref=src.artifact_id),
            EvidenceLink(kind="contract", ref="billing/retry.py:31"),
        ],
    )

    got = pg_store.get_artifact("acme", req.artifact_id)
    assert got is not None
    assert [l.kind for l in got.links] == ["artifact", "contract"]

    assert pg_store.get_artifact("beta", req.artifact_id) is None
    assert [a.artifact_id for a in pg_store.list_artifacts("acme")] == [
        src.artifact_id,
        req.artifact_id,
    ]
    assert [
        a.artifact_id for a in pg_store.list_artifacts("acme", kind="source")
    ] == [src.artifact_id]


def test_pg_artifact_update_and_link_ops(pg_store: PostgresArtifactStore) -> None:
    art = pg_store.create_artifact("acme", "decision", "v1 cut line")
    upd = pg_store.update_artifact(
        "acme", art.artifact_id, title="v1 cut line (rev)"
    )
    assert upd is not None and upd.title == "v1 cut line (rev)"

    linked = pg_store.add_link(
        "acme", art.artifact_id, EvidenceLink(kind="telemetry", ref="churn_event")
    )
    assert linked is not None and linked.links[0].ref == "churn_event"
    dedup = pg_store.add_link(
        "acme", art.artifact_id, EvidenceLink(kind="telemetry", ref="churn_event")
    )
    assert dedup is not None and len(dedup.links) == 1

    unlinked = pg_store.remove_link("acme", art.artifact_id, "telemetry", "churn_event")
    assert unlinked is not None and unlinked.links == []
    assert pg_store.delete_artifact("acme", art.artifact_id) is True
    assert pg_store.get_artifact("acme", art.artifact_id) is None


def test_pg_artifact_delete_cascades(pg_store: PostgresArtifactStore) -> None:
    art = pg_store.create_artifact(
        "acme",
        "release",
        "v1.0",
        links=[EvidenceLink(kind="artifact", ref="REQ-000000")],
    )
    assert pg_store.delete_artifact("acme", art.artifact_id) is True
    leftover = pg_store._conn.execute(
        "SELECT COUNT(*) FROM artifact_links WHERE artifact_id=%s",
        (art.artifact_id,),
    ).fetchone()[0]
    assert leftover == 0


def test_pg_field_definitions_and_attr_validation(
    pg_store: PostgresArtifactStore,
) -> None:
    from pmcursor.fields import FieldDefinition, FieldDefinitionError

    field = FieldDefinition(
        org_id="acme",
        product="web",
        key="priority",
        field_type="select",
        options=["p0", "p1"],
        required=True,
    )
    saved = pg_store.upsert_field_def(field)
    assert saved.key == "priority"
    assert [f.key for f in pg_store.list_field_defs("acme", product="web")] == [
        "priority"
    ]

    with pytest.raises(FieldDefinitionError, match="missing required"):
        pg_store.create_artifact(
            "acme", "requirement", "Web req", product="web"
        )
    ok = pg_store.create_artifact(
        "acme",
        "requirement",
        "Web req",
        product="web",
        attrs={"priority": "p0"},
    )
    assert ok.attrs["priority"] == "p0"

    # Org-wide scope does not leak into other products.
    mobile = pg_store.create_artifact(
        "acme", "requirement", "Mobile req", product="mobile"
    )
    assert mobile.product == "mobile"

    assert pg_store.delete_field_def("acme", "web", "priority") is True
    assert pg_store.delete_field_def("acme", "web", "priority") is False
