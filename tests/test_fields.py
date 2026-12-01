"""Tests for custom field definitions on artifacts (M58)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from api.server import create_app
from pmcursor.artifacts import (
    ArtifactStore,
    ArtifactStoreError,
    FileArtifactStore,
    SQLiteArtifactStore,
    effective_fields,
)
from pmcursor.cli import main as cli_main
from pmcursor.fields import (
    FieldDefinition,
    FieldDefinitionError,
    coerce_attrs_for_fields,
    validate_attrs_against_fields,
    validate_field_definition,
    validate_field_value,
)
from pmcursor.tenancy import OrgRegistry

ADMIN = {"Authorization": "Bearer admintoken"}


def _file_store(tmp_path: Path) -> FileArtifactStore:
    return FileArtifactStore(tmp_path / "artifacts.json")


def _sqlite_store(tmp_path: Path) -> SQLiteArtifactStore:
    return SQLiteArtifactStore(tmp_path / "artifacts.db")


@pytest.fixture(
    params=[_file_store, _sqlite_store], ids=["file", "sqlite"]
)
def store(request: Any, tmp_path: Path) -> ArtifactStore:
    built: ArtifactStore = request.param(tmp_path)
    return built


def _field(
    key: str = "priority",
    *,
    product: str = "",
    field_type: str = "select",
    options: list[str] | None = None,
    required: bool = False,
    org_id: str = "acme",
) -> FieldDefinition:
    return FieldDefinition(
        org_id=org_id,
        product=product,
        key=key,
        label=key.title(),
        field_type=field_type,  # type: ignore[arg-type]
        options=options if options is not None else ["p0", "p1", "p2"],
        required=required,
    )


# --- definition validation -------------------------------------------------


def test_field_key_must_be_snake_case() -> None:
    with pytest.raises(FieldDefinitionError, match="invalid field key"):
        validate_field_definition(_field("Bad-Key"))
    with pytest.raises(FieldDefinitionError, match="invalid field key"):
        validate_field_definition(_field("9lives"))


def test_select_requires_options() -> None:
    with pytest.raises(FieldDefinitionError, match="requires at least one"):
        validate_field_definition(_field(options=[]))


def test_options_only_on_select() -> None:
    with pytest.raises(FieldDefinitionError, match="only valid on select"):
        validate_field_definition(
            _field(field_type="string", options=["a", "b"])
        )


def test_duplicate_options_rejected() -> None:
    with pytest.raises(FieldDefinitionError, match="duplicate options"):
        validate_field_definition(_field(options=["a", "a"]))


def test_validate_field_value_types() -> None:
    string_f = _field("note", field_type="string", options=[])
    number_f = _field("effort", field_type="number", options=[])
    bool_f = _field("flagged", field_type="boolean", options=[])
    select_f = _field("tier", options=["gold", "silver"])

    validate_field_value(string_f, "hello")
    with pytest.raises(FieldDefinitionError, match="expects a string"):
        validate_field_value(string_f, 3)

    validate_field_value(number_f, 2.5)
    validate_field_value(number_f, 3)
    # bool is an int subclass — must not pass as a number.
    with pytest.raises(FieldDefinitionError, match="expects a number"):
        validate_field_value(number_f, True)

    validate_field_value(bool_f, False)
    with pytest.raises(FieldDefinitionError, match="expects a boolean"):
        validate_field_value(bool_f, "yes")

    validate_field_value(select_f, "gold")
    with pytest.raises(FieldDefinitionError, match="must be one of"):
        validate_field_value(select_f, "bronze")


def test_attrs_validation_undeclared_keys_pass() -> None:
    fields = [_field("priority", options=["p0", "p1"])]
    validate_attrs_against_fields(
        fields, {"priority": "p0", "anything_else": {"nested": True}}
    )


def test_attrs_validation_wrong_type_rejected() -> None:
    fields = [_field("priority", options=["p0", "p1"])]
    with pytest.raises(FieldDefinitionError, match="must be one of"):
        validate_attrs_against_fields(fields, {"priority": "p9"})


def test_required_enforced_only_when_asked() -> None:
    fields = [_field("priority", options=["p0"], required=True)]
    # Without enforce_required, absence is fine.
    validate_attrs_against_fields(fields, {})
    with pytest.raises(FieldDefinitionError, match="missing required"):
        validate_attrs_against_fields(fields, {}, enforce_required=True)


def test_effective_fields_product_overrides_org_wide() -> None:
    org_wide = _field("priority", options=["p0"])
    product_specific = _field("priority", product="web", options=["p0", "p1"])
    merged = effective_fields([org_wide, product_specific], "web")
    assert len(merged) == 1
    assert merged[0].options == ["p0", "p1"]
    # Other products see the org-wide default.
    other = effective_fields([org_wide, product_specific], "mobile")
    assert other[0].options == ["p0"]


# --- store backends ---------------------------------------------------------


def test_field_def_roundtrip(store: ArtifactStore) -> None:
    saved = store.upsert_field_def(_field())
    assert saved.created_at
    listed = store.list_field_defs("acme")
    assert [f.key for f in listed] == ["priority"]
    assert listed[0].options == ["p0", "p1", "p2"]

    # Upsert replaces in place — timestamps preserved on created_at.
    again = store.upsert_field_def(
        _field(required=True).model_copy(update={"created_at": ""})
    )
    assert again.required is True
    assert len(store.list_field_defs("acme")) == 1

    assert store.delete_field_def("acme", "", "priority") is True
    assert store.delete_field_def("acme", "", "priority") is False
    assert store.list_field_defs("acme") == []


def test_field_defs_scoped_by_org_and_product(store: ArtifactStore) -> None:
    store.upsert_field_def(_field("shared"))
    store.upsert_field_def(_field("web_only", product="web"))
    store.upsert_field_def(_field("other_org", org_id="beta"))

    acme_all = store.list_field_defs("acme")
    assert {f.key for f in acme_all} == {"shared", "web_only"}
    web = store.list_field_defs("acme", product="web")
    assert {f.key for f in web} == {"web_only"}
    beta = store.list_field_defs("beta")
    assert {f.key for f in beta} == {"other_org"}


def test_field_def_validation_rejects_bad_definition(store: ArtifactStore) -> None:
    with pytest.raises(FieldDefinitionError):
        store.upsert_field_def(_field("Bad Key!"))
    assert store.list_field_defs("acme") == []


def test_create_artifact_validates_attrs(store: ArtifactStore) -> None:
    store.upsert_field_def(_field("priority", options=["p0", "p1"]))
    with pytest.raises(FieldDefinitionError, match="must be one of"):
        store.create_artifact(
            "acme",
            "requirement",
            "Bad priority",
            attrs={"priority": "p9"},
        )
    ok = store.create_artifact(
        "acme",
        "requirement",
        "Good priority",
        attrs={"priority": "p0", "undeclared": "passes"},
    )
    assert ok.attrs["undeclared"] == "passes"


def test_create_artifact_enforces_required_fields(store: ArtifactStore) -> None:
    store.upsert_field_def(_field("priority", options=["p0"], required=True))
    with pytest.raises(FieldDefinitionError, match="missing required"):
        store.create_artifact("acme", "requirement", "Missing field")
    # Org-wide required fields apply to every product.
    ok = store.create_artifact(
        "acme",
        "requirement",
        "Mobile req",
        product="mobile",
        attrs={"priority": "p0"},
    )
    assert ok.product == "mobile"


def test_update_validates_but_does_not_require(store: ArtifactStore) -> None:
    store.upsert_field_def(_field("priority", options=["p0"], required=True))
    art = store.create_artifact(
        "acme", "requirement", "Has field", attrs={"priority": "p0"}
    )
    # Update may drop a required key — only provided values are checked.
    updated = store.update_artifact("acme", art.artifact_id, attrs={})
    assert updated is not None
    assert updated.attrs == {}
    with pytest.raises(FieldDefinitionError, match="must be one of"):
        store.update_artifact(
            "acme", art.artifact_id, attrs={"priority": "p9"}
        )


def test_product_scoped_def_validates_only_that_product(
    store: ArtifactStore,
) -> None:
    store.upsert_field_def(
        _field("tier", product="web", options=["gold"], required=True)
    )
    # web artifacts must satisfy it; mobile artifacts are unaffected.
    with pytest.raises(FieldDefinitionError, match="missing required"):
        store.create_artifact(
            "acme", "requirement", "Web req", product="web"
        )
    ok = store.create_artifact(
        "acme",
        "requirement",
        "Web req",
        product="web",
        attrs={"tier": "gold"},
    )
    assert ok.product == "web"


def test_persistence_across_store_instances(tmp_path: Path) -> None:
    path = tmp_path / "artifacts.json"
    FileArtifactStore(path).upsert_field_def(_field())
    reopened = FileArtifactStore(path)
    assert [f.key for f in reopened.list_field_defs("acme")] == ["priority"]

    db = tmp_path / "artifacts.db"
    SQLiteArtifactStore(db).upsert_field_def(_field("sqlite_field"))
    reopened_db = SQLiteArtifactStore(db)
    assert [f.key for f in reopened_db.list_field_defs("acme")] == [
        "sqlite_field"
    ]


# --- CLI surface ------------------------------------------------------------


def test_cli_field_flow(tmp_path: Path, capsys: Any) -> None:
    store_path = str(tmp_path / "artifacts.json")

    rc = cli_main(
        [
            "artifacts",
            "field-set",
            "--store",
            store_path,
            "--org-id",
            "acme",
            "--field-key",
            "priority",
            "--field-type",
            "select",
            "--field-options",
            "p0,p1,p2",
            "--field-required",
        ]
    )
    assert rc == 0
    assert "Field priority" in capsys.readouterr().out

    assert (
        cli_main(
            [
                "artifacts",
                "field-list",
                "--store",
                store_path,
                "--org-id",
                "acme",
                "--json",
            ]
        )
        == 0
    )
    listed = json.loads(capsys.readouterr().out)
    assert listed[0]["key"] == "priority"
    assert listed[0]["required"] is True
    assert listed[0]["options"] == ["p0", "p1", "p2"]

    # Artifact create now enforces the declared contract.
    assert (
        cli_main(
            [
                "artifacts",
                "create",
                "--store",
                store_path,
                "--org-id",
                "acme",
                "--kind",
                "requirement",
                "--title",
                "Missing priority",
            ]
        )
        == 2
    )
    assert "missing required" in capsys.readouterr().err

    assert (
        cli_main(
            [
                "artifacts",
                "create",
                "--store",
                store_path,
                "--org-id",
                "acme",
                "--kind",
                "requirement",
                "--title",
                "Has priority",
                "--attr",
                "priority=p1",
            ]
        )
        == 0
    )

    assert (
        cli_main(
            [
                "artifacts",
                "field-delete",
                "--store",
                store_path,
                "--org-id",
                "acme",
                "--field-key",
                "priority",
            ]
        )
        == 0
    )
    assert "Deleted field priority" in capsys.readouterr().out


def test_cli_field_set_requires_key(tmp_path: Path, capsys: Any) -> None:
    rc = cli_main(
        [
            "artifacts",
            "field-set",
            "--store",
            str(tmp_path / "a.json"),
            "--org-id",
            "acme",
        ]
    )
    assert rc == 2
    assert "--field-key" in capsys.readouterr().err


# --- API surface ------------------------------------------------------------


def _api_client(
    registry: OrgRegistry, artifact_store: ArtifactStore
) -> TestClient:
    return TestClient(
        create_app(
            api_token="admintoken",
            org_registry=registry,
            artifact_store=artifact_store,
        )
    )


def test_api_field_crud_and_authz(tmp_path: Path) -> None:
    registry = OrgRegistry(tmp_path / "orgs.json")
    _, admin_key = registry.create_org("Acme", org_id="acme")
    member_key = registry.issue_key("acme", label="ci")
    store = FileArtifactStore(tmp_path / "artifacts.json")
    client = _api_client(registry, store)
    admin = {"Authorization": f"Bearer {admin_key}"}
    member = {"Authorization": f"Bearer {member_key}"}

    # Unauthenticated reads are rejected.
    assert client.get("/v1/fields?org_id=acme").status_code == 401

    # Member keys can read definitions.
    listed = client.get("/v1/fields?org_id=acme", headers=member)
    assert listed.status_code == 200
    assert listed.json()["fields"] == []

    # Member keys cannot write the org's validation contract.
    denied = client.put(
        "/v1/fields/priority?org_id=acme",
        json={
            "field_type": "select",
            "options": ["p0", "p1"],
            "required": True,
        },
        headers=member,
    )
    assert denied.status_code == 403

    # Admin key upserts; org binding means org_id param is advisory.
    upserted = client.put(
        "/v1/fields/priority?org_id=acme&product=web",
        json={
            "field_type": "select",
            "options": ["p0", "p1"],
            "required": True,
            "label": "Priority",
        },
        headers=admin,
    )
    assert upserted.status_code == 200
    body = upserted.json()
    assert body["key"] == "priority"
    assert body["product"] == "web"
    assert body["required"] is True

    # Invalid definitions surface as 422, not 500.
    bad = client.put(
        "/v1/fields/bad?org_id=acme",
        json={"field_type": "select", "options": []},
        headers=admin,
    )
    assert bad.status_code == 422

    # Artifact create enforces the contract for the scoped product.
    rejected = client.post(
        "/v1/artifacts",
        json={
            "kind": "requirement",
            "title": "Web req",
            "product": "web",
        },
        headers=admin,
    )
    assert rejected.status_code == 422
    assert "missing required" in rejected.json()["detail"]

    accepted = client.post(
        "/v1/artifacts",
        json={
            "kind": "requirement",
            "title": "Web req",
            "product": "web",
            "attrs": {"priority": "p0"},
        },
        headers=admin,
    )
    assert accepted.status_code == 201

    # Wrong product is unaffected by the web-scoped required field.
    mobile = client.post(
        "/v1/artifacts",
        json={
            "kind": "requirement",
            "title": "Mobile req",
            "product": "mobile",
        },
        headers=admin,
    )
    assert mobile.status_code == 201

    # Delete requires admin too.
    assert (
        client.delete(
            "/v1/fields/priority?org_id=acme&product=web",
            headers=member,
        ).status_code
        == 403
    )
    deleted = client.delete(
        "/v1/fields/priority?org_id=acme&product=web", headers=admin
    )
    assert deleted.status_code == 204
    assert (
        client.delete(
            "/v1/fields/priority?org_id=acme&product=web", headers=admin
        ).status_code
        == 404
    )


def test_api_field_defs_tenant_isolated(tmp_path: Path) -> None:
    registry = OrgRegistry(tmp_path / "orgs.json")
    _, acme_admin = registry.create_org("Acme", org_id="acme")
    _, beta_admin = registry.create_org("Beta", org_id="beta")
    store = FileArtifactStore(tmp_path / "artifacts.json")
    client = _api_client(registry, store)

    client.put(
        "/v1/fields/secret?org_id=acme",
        json={"field_type": "string"},
        headers={"Authorization": f"Bearer {acme_admin}"},
    )
    # An org key bound to beta cannot see or manage acme's fields — the
    # request resolves to beta's namespace, where the field doesn't exist.
    beta = {"Authorization": f"Bearer {beta_admin}"}
    assert client.get("/v1/fields?org_id=acme", headers=beta).json()[
        "fields"
    ] == []
    assert (
        client.delete("/v1/fields/secret?org_id=acme", headers=beta).status_code
        == 404
    )
    # Deployment admin sees everything.
    listed = client.get("/v1/fields?org_id=acme", headers=ADMIN)
    assert [f["key"] for f in listed.json()["fields"]] == ["secret"]


def test_api_fields_requires_store(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for var in (
        "PMCURSOR_ARTIFACT_STORE",
        "PMCURSOR_ARTIFACT_BACKEND",
        "PMCURSOR_ORG_STORE",
        "PMCURSOR_ORG_BACKEND",
        "PMCURSOR_PG_DSN",
    ):
        monkeypatch.delenv(var, raising=False)
    client = TestClient(
        create_app(
            api_token="admintoken",
            org_registry=OrgRegistry(tmp_path / "orgs.json"),
            artifact_store=None,
        )
    )
    assert client.get("/v1/fields", headers=ADMIN).status_code == 404


# --- review-fix regressions -------------------------------------------------


def test_field_key_rejects_trailing_newline() -> None:
    with pytest.raises(FieldDefinitionError, match="invalid field key"):
        validate_field_definition(_field("priority\n"))


def test_coerce_attrs_for_fields() -> None:
    fields = [
        _field("effort", field_type="number", options=[]),
        _field("flagged", field_type="boolean", options=[]),
        _field("note", field_type="string", options=[]),
        _field("tier", options=["gold"]),
    ]
    out = coerce_attrs_for_fields(
        fields,
        "",
        {
            "effort": "3",
            "flagged": "true",
            "note": "hello",
            "tier": "gold",
            "undeclared": "1",
        },
    )
    assert out["effort"] == 3 and isinstance(out["effort"], int)
    assert out["flagged"] is True
    assert out["note"] == "hello"
    assert out["tier"] == "gold"
    # Undeclared keys and already-typed values are untouched.
    assert out["undeclared"] == "1"
    typed = coerce_attrs_for_fields(fields, "", {"effort": 2.5})
    assert typed["effort"] == 2.5
    # Unparseable strings stay strings — validation reports the mismatch.
    bad = coerce_attrs_for_fields(fields, "", {"effort": "lots"})
    assert bad["effort"] == "lots"
    with pytest.raises(FieldDefinitionError, match="expects a number"):
        validate_attrs_against_fields(fields, bad)


def test_product_move_revalidates_retained_attrs(
    store: ArtifactStore,
) -> None:
    store.upsert_field_def(_field("tier", product="web", options=["gold"]))
    art = store.create_artifact(
        "acme",
        "requirement",
        "Mobile req",
        product="mobile",
        attrs={"tier": "bronze"},
    )
    # The web-scoped select does not apply on mobile — but moving the
    # artifact into web must re-validate the retained attrs.
    with pytest.raises(FieldDefinitionError, match="must be one of"):
        store.update_artifact("acme", art.artifact_id, product="web")
    ok = store.update_artifact(
        "acme",
        art.artifact_id,
        product="web",
        attrs={"tier": "gold"},
    )
    assert ok is not None and ok.product == "web"


def test_cli_typed_attr_coercion(tmp_path: Path, capsys: Any) -> None:
    store_path = str(tmp_path / "artifacts.json")
    assert (
        cli_main(
            [
                "artifacts",
                "field-set",
                "--store",
                store_path,
                "--org-id",
                "acme",
                "--field-key",
                "effort",
                "--field-type",
                "number",
            ]
        )
        == 0
    )
    capsys.readouterr()
    assert (
        cli_main(
            [
                "artifacts",
                "create",
                "--store",
                store_path,
                "--org-id",
                "acme",
                "--kind",
                "requirement",
                "--title",
                "Typed effort",
                "--attr",
                "effort=3",
            ]
        )
        == 0
    )
    out = capsys.readouterr().out
    art_id = out.split("\t")[0].strip()
    assert (
        cli_main(
            [
                "artifacts",
                "show",
                "--store",
                store_path,
                "--org-id",
                "acme",
                "--artifact-id",
                art_id,
                "--json",
            ]
        )
        == 0
    )
    shown = json.loads(capsys.readouterr().out)
    assert shown["attrs"]["effort"] == 3


def test_api_ingest_batch_is_atomic(tmp_path: Path) -> None:
    registry = OrgRegistry(tmp_path / "orgs.json")
    _, admin_key = registry.create_org("Acme", org_id="acme")
    store = FileArtifactStore(tmp_path / "artifacts.json")
    client = _api_client(registry, store)
    admin = {"Authorization": f"Bearer {admin_key}"}

    client.put(
        "/v1/fields/priority?org_id=acme",
        json={"field_type": "select", "options": ["p0", "p1"]},
        headers=admin,
    )
    csv_body = "title,priority\nGood one,p0\nBad one,p9\n"
    rejected = client.post(
        "/v1/artifacts/ingest",
        json={"format": "csv", "content": csv_body, "product": "web"},
        headers=admin,
    )
    assert rejected.status_code == 422
    assert "must be one of" in rejected.json()["detail"]
    # Nothing was persisted — a corrected retry cannot duplicate.
    listed = client.get("/v1/artifacts?org_id=acme", headers=admin)
    assert listed.json()["artifacts"] == []


def test_handoff_blocked_before_dispatch_by_field_contract(
    store: ArtifactStore,
) -> None:
    from pmcursor.fields import FieldDefinition
    from pmcursor.handoff import handoff_requirement

    class _Gateway:
        def __init__(self) -> None:
            self.calls: list[Any] = []

        def call_tool(
            self, name: str, arguments: dict[str, Any], trace_id: str
        ) -> dict[str, Any]:
            self.calls.append(name)
            return {"jsonrpc": "2.0", "id": "x", "result": {"content": []}}

    art = store.create_artifact(
        "acme", "requirement", "Blocked req", product="web"
    )
    # A declared `handoff` string field collides with the stamp dict —
    # the attempt must fail before tools/call, not after dispatch.
    store.upsert_field_def(
        FieldDefinition(org_id="acme", key="handoff", field_type="string")
    )
    gw = _Gateway()
    with pytest.raises(ArtifactStoreError, match="field definitions"):
        handoff_requirement(
            store,
            "acme",
            art.artifact_id,
            gateway=gw,
            tool="tasks__create_task",
        )
    assert gw.calls == []


def test_api_ingest_required_field_defaults(tmp_path: Path) -> None:
    registry = OrgRegistry(tmp_path / "orgs.json")
    _, admin_key = registry.create_org("Acme", org_id="acme")
    store = FileArtifactStore(tmp_path / "artifacts.json")
    client = _api_client(registry, store)
    admin = {"Authorization": f"Bearer {admin_key}"}

    # Org-wide required field: ingest cannot invent the value, so the
    # request must supply it via attrs defaults.
    client.put(
        "/v1/fields/priority?org_id=acme",
        json={
            "field_type": "select",
            "options": ["p0", "p1"],
            "required": True,
        },
        headers=admin,
    )
    csv_body = "title\nOne\nTwo\n"
    missing = client.post(
        "/v1/artifacts/ingest",
        json={"format": "csv", "content": csv_body},
        headers=admin,
    )
    assert missing.status_code == 422
    ok = client.post(
        "/v1/artifacts/ingest",
        json={
            "format": "csv",
            "content": csv_body,
            "attrs": {"priority": "p0"},
        },
        headers=admin,
    )
    assert ok.status_code == 201
    assert ok.json()["created"] == 2
    for view in ok.json()["artifacts"]:
        assert view["attrs"]["priority"] == "p0"
        assert view["attrs"]["ingest_format"] == "csv"


def test_cli_ingest_attr_defaults(tmp_path: Path, capsys: Any) -> None:
    store_path = str(tmp_path / "artifacts.json")
    feedback = tmp_path / "feedback.csv"
    feedback.write_text("title\nOne\nTwo\n", encoding="utf-8")
    assert (
        cli_main(
            [
                "artifacts",
                "field-set",
                "--store",
                store_path,
                "--org-id",
                "acme",
                "--field-key",
                "priority",
                "--field-type",
                "select",
                "--field-options",
                "p0,p1",
                "--field-required",
            ]
        )
        == 0
    )
    capsys.readouterr()
    base = [
        "artifacts",
        "ingest",
        "--store",
        store_path,
        "--org-id",
        "acme",
        "--file",
        str(feedback),
        "--json",
    ]
    # Without defaults the org-wide required field rejects the batch.
    assert cli_main(base) == 2
    assert "priority" in capsys.readouterr().err
    # --attr supplies the default for every item.
    assert cli_main(base + ["--attr", "priority=p1"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["created"] == 2


def test_cli_field_list_empty_product_filter(
    tmp_path: Path, capsys: Any
) -> None:
    store_path = str(tmp_path / "artifacts.json")
    # Org-wide def + product-scoped def.
    assert (
        cli_main(
            [
                "artifacts",
                "field-set",
                "--store",
                store_path,
                "--org-id",
                "acme",
                "--field-key",
                "shared",
                "--field-type",
                "string",
            ]
        )
        == 0
    )
    assert (
        cli_main(
            [
                "artifacts",
                "field-set",
                "--store",
                store_path,
                "--org-id",
                "acme",
                "--product",
                "web",
                "--field-key",
                "web_only",
                "--field-type",
                "string",
            ]
        )
        == 0
    )
    capsys.readouterr()
    # Explicit "" means org-wide defs only — not every product.
    assert (
        cli_main(
            [
                "artifacts",
                "field-list",
                "--store",
                store_path,
                "--org-id",
                "acme",
                "--product",
                "",
                "--json",
            ]
        )
        == 0
    )
    defs = json.loads(capsys.readouterr().out)
    keys = {d["key"] for d in defs}
    assert keys == {"shared"}


def test_api_ingest_csv_attrs_are_coerced(tmp_path: Path) -> None:
    registry = OrgRegistry(tmp_path / "orgs.json")
    _, admin_key = registry.create_org("Acme", org_id="acme")
    store = FileArtifactStore(tmp_path / "artifacts.json")
    client = _api_client(registry, store)
    admin = {"Authorization": f"Bearer {admin_key}"}

    client.put(
        "/v1/fields/effort?org_id=acme",
        json={"field_type": "number"},
        headers=admin,
    )
    # CSV cells arrive as strings; the API must coerce like the CLI.
    ok = client.post(
        "/v1/artifacts/ingest",
        json={
            "format": "csv",
            "content": "title,effort\nExample,3\n",
        },
        headers=admin,
    )
    assert ok.status_code == 201
    attrs = ok.json()["artifacts"][0]["attrs"]
    assert attrs["effort"] == 3 and isinstance(attrs["effort"], int)


def test_handoff_receipt_survives_mid_flight_field_def(
    store: ArtifactStore,
) -> None:
    from pmcursor.fields import FieldDefinition
    from pmcursor.handoff import handoff_requirement

    class _Gateway:
        def call_tool(
            self, name: str, arguments: dict[str, Any], trace_id: str
        ) -> dict[str, Any]:
            return {"jsonrpc": "2.0", "id": "x", "result": {"content": []}}

    class _DefAppearsStore:
        """Simulates an admin declaring `handoff` during tools/call."""

        def __init__(self, inner: ArtifactStore) -> None:
            self._inner = inner
            self._armed = False

        def __getattr__(self, name: str) -> Any:
            return getattr(self._inner, name)

        def update_artifact(self, *a: Any, **kw: Any) -> Any:
            attrs = kw.get("attrs")
            if not self._armed and isinstance(attrs, dict) and "handoff" in attrs:
                self._armed = True
                self._inner.upsert_field_def(
                    FieldDefinition(
                        org_id="acme", key="handoff", field_type="string"
                    )
                )
            return self._inner.update_artifact(*a, **kw)

    art = store.create_artifact(
        "acme", "requirement", "Racy req", product="web"
    )
    receipt = handoff_requirement(
        _DefAppearsStore(store),
        "acme",
        art.artifact_id,
        gateway=_Gateway(),
        tool="tasks__create_task",
    )
    assert receipt.status == "dispatched"
    # The accepted task's receipt must be durable — under the reserved
    # dotted key when `handoff` became undeclarable mid-flight.
    saved = store.get_artifact("acme", art.artifact_id)
    assert saved is not None
    stamped = saved.attrs.get("handoff.receipt") or saved.attrs.get(
        "handoff"
    )
    assert stamped is not None
    assert stamped["trace_id"] == receipt.trace_id
