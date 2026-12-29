from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from api.server import create_app
from attestline.tenancy import (
    OrgRegistry,
    OrgRegistryError,
    SQLiteOrgRegistry,
    _usage_period,
    default_org_registry,
    migrate_registry,
    org_registry_for_path,
    seconds_until_next_usage_period,
)


def _registry(tmp_path: Path) -> OrgRegistry:
    return OrgRegistry(tmp_path / "orgs.json")


def test_create_org_issues_prefixed_key_and_stores_hash_only(
    tmp_path: Path,
) -> None:
    registry = _registry(tmp_path)
    org, api_key = registry.create_org("Acme Corp")
    assert org.org_id == "acme-corp"
    assert api_key.startswith("alk_")
    raw = (tmp_path / "orgs.json").read_text()
    assert api_key.split("_", 2)[2] not in raw
    assert org.keys[0].key_hash in raw


def test_create_org_legacy_pmk_prefix_still_resolves(tmp_path: Path) -> None:
    registry = _registry(tmp_path)
    org, api_key = registry.create_org("Acme Corp")
    legacy_key = "pmk_" + api_key.split("_", 1)[1]
    assert registry.resolve_key(legacy_key) == org.org_id


def test_create_org_rejects_duplicate_and_invalid_ids(tmp_path: Path) -> None:
    registry = _registry(tmp_path)
    registry.create_org("Acme", org_id="acme")
    with pytest.raises(OrgRegistryError):
        registry.create_org("Acme Again", org_id="acme")
    with pytest.raises(OrgRegistryError):
        registry.create_org("Bad Id", org_id="NO SPACES")
    with pytest.raises(OrgRegistryError):
        registry.create_org("")


def test_issue_key_and_revoke(tmp_path: Path) -> None:
    registry = _registry(tmp_path)
    _org, first_key = registry.create_org("Acme", org_id="acme")
    second_key = registry.issue_key("acme", label="ci")
    assert second_key != first_key
    assert registry.resolve_key(second_key) == "acme"

    key_id = second_key.split("_")[1]
    assert registry.revoke_key(key_id) is True
    assert registry.resolve_key(second_key) is None
    assert registry.resolve_key(first_key) == "acme"
    assert registry.revoke_key("nonexistent") is False
    with pytest.raises(OrgRegistryError):
        registry.issue_key("missing-org")


def test_resolve_key_rejects_malformed_and_wrong_secret(tmp_path: Path) -> None:
    registry = _registry(tmp_path)
    _, api_key = registry.create_org("Acme", org_id="acme")
    key_id = api_key.split("_")[1]
    assert registry.resolve_key("not-a-key") is None
    assert registry.resolve_key(f"pmk_{key_id}_deadbeef") is None
    assert registry.resolve_key("pmk__secret") is None
    assert registry.resolve_key("pmk_zzzz_secret") is None


def test_resolve_key_stamps_last_used(tmp_path: Path) -> None:
    store = tmp_path / "orgs.json"
    registry = OrgRegistry(store)
    _, api_key = registry.create_org("Acme", org_id="acme")
    assert registry.resolve_key(api_key) == "acme"
    reloaded = OrgRegistry(store)
    org = reloaded.get_org("acme")
    assert org is not None
    assert org.keys[0].last_used_at is not None


def test_registry_persists_across_reloads(tmp_path: Path) -> None:
    store = tmp_path / "orgs.json"
    registry = OrgRegistry(store)
    registry.create_org("Acme", org_id="acme")
    registry.create_org("Beta", org_id="beta")
    reloaded = OrgRegistry(store)
    assert [o.org_id for o in reloaded.list_orgs()] == ["acme", "beta"]


def test_default_org_registry_env_gated(tmp_path: Path) -> None:
    assert default_org_registry({}) is None
    store = tmp_path / "orgs.json"
    registry = default_org_registry({"ATTESTLINE_ORG_STORE": str(store)})
    assert registry is not None
    assert registry.store_path == store


def test_whoami_open_mode_without_auth() -> None:
    client = TestClient(create_app(api_token=""))
    body = client.get("/v1/whoami").json()
    assert body == {
        "authenticated": False,
        "auth": "open",
        "org_id": None,
        "role": None,
        "expires_at": None,
    }


def test_whoami_admin_token(tmp_path: Path) -> None:
    registry = _registry(tmp_path)
    client = TestClient(create_app(api_token="admintoken", org_registry=registry))
    resp = client.get("/v1/whoami", headers={"Authorization": "Bearer admintoken"})
    assert resp.status_code == 200
    assert resp.json() == {
        "authenticated": True,
        "auth": "admin",
        "org_id": None,
        "role": None,
        "expires_at": None,
    }


def test_org_key_authenticates_and_binds(tmp_path: Path) -> None:
    registry = _registry(tmp_path)
    _, api_key = registry.create_org("Acme", org_id="acme")
    client = TestClient(create_app(org_registry=registry))

    whoami = client.get("/v1/whoami", headers={"Authorization": f"Bearer {api_key}"})
    assert whoami.status_code == 200
    assert whoami.json() == {
        "authenticated": True,
        "auth": "org-key",
        "org_id": "acme",
        "role": "admin",
        "expires_at": None,
    }

    # The org key authenticates real endpoints too — a bad key gets 401.
    denied = client.post(
        "/v1/index",
        json={"repo_root": "."},
        headers={"Authorization": "Bearer pmk_wrong_key"},
    )
    assert denied.status_code == 401


def test_org_key_via_x_attestline_token_header(tmp_path: Path) -> None:
    registry = _registry(tmp_path)
    _, api_key = registry.create_org("Acme", org_id="acme")
    client = TestClient(create_app(org_registry=registry))
    resp = client.get("/v1/whoami", headers={"X-Attestline-Token": api_key})
    assert resp.status_code == 200
    assert resp.json()["org_id"] == "acme"


def test_revoked_key_denied(tmp_path: Path) -> None:
    registry = _registry(tmp_path)
    _, api_key = registry.create_org("Acme", org_id="acme")
    registry.revoke_key(api_key.split("_")[1])
    client = TestClient(create_app(org_registry=registry))
    resp = client.get("/v1/whoami", headers={"Authorization": f"Bearer {api_key}"})
    assert resp.status_code == 401


def test_admin_and_org_keys_coexist(tmp_path: Path) -> None:
    registry = _registry(tmp_path)
    _, api_key = registry.create_org("Acme", org_id="acme")
    client = TestClient(create_app(api_token="admintoken", org_registry=registry))
    admin = client.get("/v1/whoami", headers={"Authorization": "Bearer admintoken"})
    org = client.get("/v1/whoami", headers={"Authorization": f"Bearer {api_key}"})
    assert admin.json()["auth"] == "admin"
    assert org.json()["org_id"] == "acme"


def test_cli_orgs_lifecycle(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    from attestline.cli import main

    store = tmp_path / "orgs.json"
    assert main(["orgs", "create", "--name", "Acme Corp", "--store", str(store)]) == 0
    out = capsys.readouterr().out
    api_key = next(line.split(": ", 1)[1] for line in out.splitlines() if "API key" in line)
    assert api_key.startswith("alk_")

    assert main(["orgs", "list", "--store", str(store), "--json"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["orgs"][0]["org_id"] == "acme-corp"

    assert main(["orgs", "issue-key", "--org-id", "acme-corp", "--store", str(store)]) == 0
    key_id = api_key.split("_")[1]
    assert main(["orgs", "revoke-key", "--key-id", key_id, "--store", str(store)]) == 0
    assert OrgRegistry(store).resolve_key(api_key) is None


def test_peek_resolve_does_not_stamp(tmp_path: Path) -> None:
    registry = _registry(tmp_path)
    _, api_key = registry.create_org("Acme", org_id="acme")
    assert registry.resolve_key(api_key, record_use=False) == "acme"
    org = registry.get_org("acme")
    assert org is not None
    assert org.keys[0].last_used_at is None


def test_org_key_denied_on_admin_endpoints(tmp_path: Path) -> None:
    registry = _registry(tmp_path)
    _, api_key = registry.create_org("Acme", org_id="acme")
    client = TestClient(create_app(org_registry=registry))
    headers = {"Authorization": f"Bearer {api_key}"}

    resp = client.post("/v1/cache/clear", headers=headers)
    assert resp.status_code == 403

    resp = client.get(
        "/v1/github-app/manifest",
        params={"webhook_url": "https://x.example.com/hook"},
        headers=headers,
    )
    assert resp.status_code == 403

    resp = client.post("/v1/github-app/installations/123/token", headers=headers)
    assert resp.status_code == 403


def test_admin_token_still_reaches_admin_endpoints(tmp_path: Path) -> None:
    registry = _registry(tmp_path)
    _, api_key = registry.create_org("Acme", org_id="acme")
    client = TestClient(create_app(api_token="admintoken", org_registry=registry))
    headers = {"Authorization": "Bearer admintoken"}
    resp = client.post("/v1/cache/clear", headers=headers)
    assert resp.status_code == 200
    # Org key on the same deployment is still 403'd on the admin route.
    denied = client.post("/v1/cache/clear", headers={"Authorization": f"Bearer {api_key}"})
    assert denied.status_code == 403


def test_org_scoped_index_cache(tmp_path: Path) -> None:
    registry = _registry(tmp_path)
    _, key_a = registry.create_org("Acme", org_id="acme")
    _, key_b = registry.create_org("Beta", org_id="beta")
    registry.add_workspace_root("acme", ".")
    registry.add_workspace_root("beta", ".")
    from attestline.mcp_server import RepoIndexCache

    cache = RepoIndexCache()
    client = TestClient(create_app(org_registry=registry, repo_cache=cache))
    body = {"repo_root": "."}
    client.post("/v1/index", json=body, headers={"Authorization": f"Bearer {key_a}"})
    client.post("/v1/index", json=body, headers={"Authorization": f"Bearer {key_a}"})
    assert cache.size == 1
    client.post("/v1/index", json=body, headers={"Authorization": f"Bearer {key_b}"})
    assert cache.size == 2


def test_org_scoped_rate_limit_bucket(tmp_path: Path) -> None:
    registry = _registry(tmp_path)
    _, key_a = registry.create_org("Acme", org_id="acme")
    _, key_b = registry.create_org("Beta", org_id="beta")
    client = TestClient(create_app(org_registry=registry, rate_limit_per_minute=1))
    first = client.get("/v1/whoami", headers={"Authorization": f"Bearer {key_a}"})
    second = client.get("/v1/whoami", headers={"Authorization": f"Bearer {key_a}"})
    assert first.status_code == 200
    assert second.status_code == 429
    # Org B has its own bucket — not starved by org A's limit.
    other = client.get("/v1/whoami", headers={"Authorization": f"Bearer {key_b}"})
    assert other.status_code == 200


def test_metrics_requires_admin_when_auth_configured(tmp_path: Path) -> None:
    registry = _registry(tmp_path)
    _, api_key = registry.create_org("Acme", org_id="acme")
    client = TestClient(create_app(api_token="admintoken", org_registry=registry))
    # Global counters span tenants — org keys and anonymous callers get nothing.
    assert client.get("/metrics").status_code == 401
    assert client.get("/metrics", headers={"Authorization": f"Bearer {api_key}"}).status_code == 403
    resp = client.get("/metrics", headers={"Authorization": "Bearer admintoken"})
    assert resp.status_code == 200
    assert "attestline_http_requests_total" in resp.text


def test_metrics_open_in_unauthenticated_mode() -> None:
    client = TestClient(create_app(api_token=""))
    assert client.get("/metrics").status_code == 200


def test_audit_log_events_and_no_secret_leakage(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    import logging

    registry = _registry(tmp_path)
    client = TestClient(create_app(api_token="admintoken", org_registry=registry))
    with caplog.at_level(logging.INFO, logger="attestline.audit"):
        _, api_key = registry.create_org("Acme", org_id="acme")
        key_id = api_key.split("_")[1]
        # auth_failure: bad token
        assert (
            client.post(
                "/v1/index",
                json={"repo_root": "."},
                headers={"Authorization": "Bearer wrong"},
            ).status_code
            == 401
        )
        # admin_denied: org key on admin-only endpoint
        assert (
            client.post(
                "/v1/cache/clear",
                headers={"Authorization": f"Bearer {api_key}"},
            ).status_code
            == 403
        )
        registry.revoke_key(key_id)

    text = caplog.text
    for event in (
        "event=org_created org_id=acme",
        "event=auth_failure",
        "event=admin_denied org_id=acme",
        "event=org_key_revoked org_id=acme",
    ):
        assert event in text, event
    # The plaintext key secret and the admin token must never reach audit logs.
    secret = api_key.split("_", 2)[2]
    assert secret not in text
    assert "admintoken" not in text


def test_audit_rate_limited_event(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    import logging

    registry = _registry(tmp_path)
    _, api_key = registry.create_org("Acme", org_id="acme")
    client = TestClient(create_app(org_registry=registry, rate_limit_per_minute=1))
    with caplog.at_level(logging.WARNING, logger="attestline.audit"):
        client.get("/v1/whoami", headers={"Authorization": f"Bearer {api_key}"})
        client.get("/v1/whoami", headers={"Authorization": f"Bearer {api_key}"})
    assert "event=rate_limited" in caplog.text
    assert "bucket=org" in caplog.text


def test_audit_events_carry_request_id(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    import logging

    client = TestClient(create_app(api_token="admintoken"))
    with caplog.at_level(logging.WARNING, logger="attestline.audit"):
        response = client.post(
            "/v1/index",
            json={"repo_root": "."},
            headers={
                "Authorization": "Bearer wrong",
                "X-Request-ID": "req-test-123",
            },
        )
    assert response.status_code == 401
    assert "event=auth_failure org_id= presented=True request_id=req-test-123" in caplog.text


def test_audit_events_generate_request_id(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    import logging
    import re

    client = TestClient(create_app(api_token="admintoken"))
    with caplog.at_level(logging.WARNING, logger="attestline.audit"):
        response = client.post(
            "/v1/index",
            json={"repo_root": "."},
            headers={"Authorization": "Bearer wrong"},
        )
    assert response.status_code == 401
    request_id = response.headers["x-request-id"]
    match = re.search(r"event=auth_failure .*request_id=(\S+)", caplog.text)
    assert match is not None
    assert match.group(1) == request_id


def test_org_workspace_roots_gate_repo_access(tmp_path: Path) -> None:
    registry = _registry(tmp_path)
    _, api_key = registry.create_org("Acme", org_id="acme")
    allowed = tmp_path / "acme-repo"
    allowed.mkdir()
    (allowed / "x.py").write_text("def f() -> int:\n    return 1\n")
    registry.add_workspace_root("acme", str(allowed))
    client = TestClient(create_app(org_registry=registry))

    headers = {"Authorization": f"Bearer {api_key}"}
    ok = client.post("/v1/index", json={"repo_root": str(allowed)}, headers=headers)
    assert ok.status_code == 200
    # A path outside the registered roots is denied — even though the org
    # key is valid and the directory exists.
    outside = tmp_path / "other-repo"
    outside.mkdir()
    denied = client.post("/v1/index", json={"repo_root": str(outside)}, headers=headers)
    assert denied.status_code == 403
    assert "org workspace" in denied.json()["detail"]


def test_org_without_roots_cannot_index_any_repo(tmp_path: Path) -> None:
    registry = _registry(tmp_path)
    _, api_key = registry.create_org("Acme", org_id="acme")
    client = TestClient(create_app(org_registry=registry))
    denied = client.post(
        "/v1/index",
        json={"repo_root": "."},
        headers={"Authorization": f"Bearer {api_key}"},
    )
    assert denied.status_code == 403


def test_remove_workspace_root_restores_denial(tmp_path: Path) -> None:
    registry = _registry(tmp_path)
    _, api_key = registry.create_org("Acme", org_id="acme")
    registry.add_workspace_root("acme", ".")
    client = TestClient(create_app(org_registry=registry))
    headers = {"Authorization": f"Bearer {api_key}"}
    ok = client.post("/v1/index", json={"repo_root": "."}, headers=headers)
    assert ok.status_code == 200
    registry.remove_workspace_root("acme", ".")
    denied = client.post("/v1/index", json={"repo_root": "."}, headers=headers)
    assert denied.status_code == 403


def test_admin_token_bypasses_org_roots(tmp_path: Path) -> None:
    registry = _registry(tmp_path)
    client = TestClient(create_app(api_token="admintoken", org_registry=registry))
    resp = client.post(
        "/v1/index",
        json={"repo_root": "."},
        headers={"Authorization": "Bearer admintoken"},
    )
    assert resp.status_code == 200


def test_verify_passes_on_healthy_and_missing_store(tmp_path: Path) -> None:
    registry = _registry(tmp_path)
    registry.verify()
    registry.create_org("Acme", org_id="acme")
    registry.verify()


def test_verify_raises_on_corrupt_and_schema_invalid_store(
    tmp_path: Path,
) -> None:
    store = tmp_path / "orgs.json"
    store.write_text("{not json", encoding="utf-8")
    with pytest.raises(OrgRegistryError):
        _registry(tmp_path).verify()

    registry = OrgRegistry(tmp_path / "other.json")
    (tmp_path / "other.json").write_text(
        json.dumps({"orgs": [{"org_id": "UPPER INVALID"}]}),
        encoding="utf-8",
    )
    with pytest.raises(OrgRegistryError):
        registry.verify()


def test_verify_rejects_directory_at_store_path(tmp_path: Path) -> None:
    store_dir = tmp_path / "orgs.json"
    store_dir.mkdir()
    with pytest.raises(OrgRegistryError):
        OrgRegistry(store_dir)


def test_readyz_reports_degraded_when_org_store_breaks(tmp_path: Path) -> None:
    registry = _registry(tmp_path)
    client = TestClient(create_app(api_token="admintoken", org_registry=registry))
    assert client.get("/readyz").status_code == 200

    registry.store_path.write_text("{corrupt", encoding="utf-8")
    resp = client.get("/readyz")
    assert resp.status_code == 503
    assert resp.json()["detail"] == "org_store_unreadable"


def _sqlite_registry(tmp_path: Path) -> SQLiteOrgRegistry:
    return SQLiteOrgRegistry(tmp_path / "orgs.db")


def test_sqlite_backend_parity_with_file_backend(tmp_path: Path) -> None:
    file_reg = OrgRegistry(tmp_path / "orgs.json")
    lite_reg = _sqlite_registry(tmp_path)

    for reg in (file_reg, lite_reg):
        org, key = reg.create_org("Acme Corp")
        assert org.org_id == "acme-corp"
        assert key.startswith("alk_")
        assert reg.resolve_key(key) == "acme-corp"
        reg.issue_key("acme-corp", label="ci")
        reg.add_workspace_root("acme-corp", str(tmp_path))
        reg.revoke_key(key.split("_")[1])
        assert reg.resolve_key(key) is None
        reg.record_sso_sign_in("acme-corp", "octocat")
        reg.record_sso_sign_in("acme-corp", "octocat")
        reg.set_plan("acme-corp", "team")
        reg.verify()

    file_org = file_reg.get_org("acme-corp")
    lite_org = lite_reg.get_org("acme-corp")
    assert file_org is not None and lite_org is not None
    for org in (file_org, lite_org):
        assert [m.subject for m in org.sso_members] == ["octocat"]
        assert org.sso_members[0].sign_in_count == 2
    file_dump = file_org.model_dump(mode="json")
    lite_dump = lite_org.model_dump(mode="json")
    for dump in (file_dump, lite_dump):
        dump.pop("created_at")
        for member in dump["sso_members"]:
            for field in ("first_seen_at", "last_seen_at"):
                member.pop(field)
        for key in dump["keys"]:
            for field in ("key_id", "key_hash", "created_at", "last_used_at"):
                key.pop(field)
    assert lite_dump == file_dump


def test_record_sso_sign_in_upserts(tmp_path: Path) -> None:
    for reg in (_registry(tmp_path), _sqlite_registry(tmp_path)):
        reg.create_org("Acme Corp")
        updated = reg.record_sso_sign_in("acme-corp", "octocat")
        assert len(updated.sso_members) == 1
        member = updated.sso_members[0]
        assert member.subject == "octocat"
        assert member.sign_in_count == 1
        assert member.first_seen_at == member.last_seen_at

        again = reg.record_sso_sign_in("acme-corp", "octocat")
        assert len(again.sso_members) == 1
        assert again.sso_members[0].sign_in_count == 2
        assert again.sso_members[0].first_seen_at == member.first_seen_at

        reg.record_sso_sign_in("acme-corp", "hubot")
        org = reg.get_org("acme-corp")
        assert org is not None
        assert sorted(m.subject for m in org.sso_members) == ["hubot", "octocat"]

        with pytest.raises(OrgRegistryError):
            reg.record_sso_sign_in("nope", "ghost")


def test_sqlite_multi_instance_writes(tmp_path: Path) -> None:
    reg_a = _sqlite_registry(tmp_path)
    reg_b = _sqlite_registry(tmp_path)

    _, key_a = reg_a.create_org("Acme", org_id="acme")
    _, key_b = reg_b.create_org("Beta", org_id="beta")

    assert reg_a.get_org("beta") is not None
    assert reg_b.get_org("acme") is not None
    reg_a.add_workspace_root("acme", str(tmp_path))
    acme_via_b = reg_b.get_org("acme")
    assert acme_via_b is not None
    assert str(tmp_path.resolve()) in acme_via_b.workspace_roots
    assert reg_b.resolve_key(key_a) == "acme"
    assert reg_a.resolve_key(key_b) == "beta"


def test_sqlite_rejects_garbage_and_directory(tmp_path: Path) -> None:
    bad = tmp_path / "garbage.db"
    bad.write_bytes(b"not a sqlite database")
    with pytest.raises(OrgRegistryError):
        SQLiteOrgRegistry(bad)

    store_dir = tmp_path / "dir.db"
    store_dir.mkdir()
    with pytest.raises(OrgRegistryError):
        SQLiteOrgRegistry(store_dir)


def test_backend_selection(tmp_path: Path) -> None:
    assert isinstance(org_registry_for_path(tmp_path / "a.json"), OrgRegistry)
    assert isinstance(org_registry_for_path(tmp_path / "a.db", "sqlite"), SQLiteOrgRegistry)
    assert isinstance(
        default_org_registry(
            {"ATTESTLINE_ORG_STORE": str(tmp_path / "b.db"), "ATTESTLINE_ORG_BACKEND": "sqlite"}
        ),
        SQLiteOrgRegistry,
    )
    assert default_org_registry({}) is None
    with pytest.raises(OrgRegistryError):
        org_registry_for_path(tmp_path / "c.json", "banana")


def _assert_org_semantics_equal(
    src: OrgRegistry | SQLiteOrgRegistry, dest: OrgRegistry | SQLiteOrgRegistry, org_id: str
) -> None:
    src_org = src.get_org(org_id)
    dest_org = dest.get_org(org_id)
    assert src_org is not None and dest_org is not None
    assert (
        src_org.org_id,
        src_org.name,
        src_org.workspace_roots,
        src_org.github_orgs,
        src_org.usage_period,
        src_org.usage_count,
        src_org.monthly_request_quota,
        [
            (m.subject, m.first_seen_at, m.last_seen_at, m.sign_in_count)
            for m in src_org.sso_members
        ],
    ) == (
        dest_org.org_id,
        dest_org.name,
        dest_org.workspace_roots,
        dest_org.github_orgs,
        dest_org.usage_period,
        dest_org.usage_count,
        dest_org.monthly_request_quota,
        [
            (m.subject, m.first_seen_at, m.last_seen_at, m.sign_in_count)
            for m in dest_org.sso_members
        ],
    )
    assert sorted(
        (k.key_id, k.key_hash, k.label, k.revoked, k.last_used_at) for k in src_org.keys
    ) == sorted((k.key_id, k.key_hash, k.label, k.revoked, k.last_used_at) for k in dest_org.keys)


def test_migrate_file_to_sqlite_preserves_org_state(tmp_path: Path) -> None:
    file_reg = _registry(tmp_path)
    _, key = file_reg.create_org("Acme Corp")
    file_reg.issue_key("acme-corp", label="ci")
    file_reg.add_workspace_root("acme-corp", str(tmp_path))
    file_reg.set_github_orgs("acme-corp", ["My-Co"])
    file_reg.record_sso_sign_in("acme-corp", "octocat")
    file_reg.set_monthly_quota("acme-corp", 10_000)
    file_reg.resolve_key(key)  # stamps last_used_at + meters one request
    org = file_reg.get_org("acme-corp")
    assert org is not None
    file_reg.revoke_key(org.keys[1].key_id)

    lite_dest = _sqlite_registry(tmp_path)
    assert migrate_registry(file_reg, lite_dest) == 1

    _assert_org_semantics_equal(file_reg, lite_dest, "acme-corp")
    # Plaintext key still resolves on the migrated store (hash preserved).
    assert lite_dest.resolve_key(key) == "acme-corp"


def test_migrate_sqlite_to_file_preserves_org_state(tmp_path: Path) -> None:
    lite_reg = _sqlite_registry(tmp_path)
    _, key = lite_reg.create_org("Beta")
    lite_reg.add_workspace_root("beta", str(tmp_path))

    file_dest = _registry(tmp_path)
    assert migrate_registry(lite_reg, file_dest) == 1

    _assert_org_semantics_equal(lite_reg, file_dest, "beta")
    assert file_dest.resolve_key(key) == "beta"


def test_migrate_refuses_nonempty_dest(tmp_path: Path) -> None:
    src = _registry(tmp_path)
    src.create_org("Acme")
    dest = _sqlite_registry(tmp_path)
    dest.create_org("Existing")
    with pytest.raises(OrgRegistryError, match="not empty"):
        migrate_registry(src, dest)


def test_migrate_empty_source_is_noop(tmp_path: Path) -> None:
    src = _registry(tmp_path)
    dest = _sqlite_registry(tmp_path)
    assert migrate_registry(src, dest) == 0


def test_roles_on_both_backends(tmp_path: Path) -> None:
    file_reg = OrgRegistry(tmp_path / "orgs.json")
    lite_reg = _sqlite_registry(tmp_path)
    for reg in (file_reg, lite_reg):
        org, _ = reg.create_org("Acme")
        assert org.keys[0].role == "admin"  # initial key bootstraps self-admin
        member_key = reg.issue_key("acme", label="dev")
        admin_key = reg.issue_key("acme", label="ops", role="admin")
        roles = {k.key_id: k.role for k in reg.get_org("acme").keys}  # type: ignore[union-attr]
        assert len(roles) == 3
        assert roles[member_key.split("_")[1]] == "member"
        assert roles[admin_key.split("_")[1]] == "admin"


def test_sqlite_migrates_store_without_role_column(tmp_path: Path) -> None:
    """A pre-role org_keys table gains the role column on open."""
    import sqlite3

    db = tmp_path / "orgs.db"
    conn = sqlite3.connect(str(db))
    conn.executescript(
        """
        CREATE TABLE orgs(org_id TEXT PRIMARY KEY, name TEXT NOT NULL, created_at TEXT NOT NULL);
        CREATE TABLE org_keys(
            key_id TEXT PRIMARY KEY,
            org_id TEXT NOT NULL REFERENCES orgs(org_id),
            key_hash TEXT NOT NULL,
            label TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            last_used_at TEXT,
            revoked INTEGER NOT NULL DEFAULT 0
        );
        CREATE TABLE org_roots(
            org_id TEXT NOT NULL REFERENCES orgs(org_id),
            root TEXT NOT NULL,
            PRIMARY KEY (org_id, root)
        );
        INSERT INTO orgs VALUES('acme', 'Acme', '2025-01-01T00:00:00+00:00');
        INSERT INTO org_keys(key_id, org_id, key_hash, label, created_at)
            VALUES('abc123', 'acme', 'deadbeef', 'initial', '2025-01-01T00:00:00+00:00');
        """
    )
    conn.close()

    reg = SQLiteOrgRegistry(db)
    org = reg.get_org("acme")
    assert org is not None
    assert org.keys[0].role == "member"  # pre-role rows migrate to member
    # And role issuance works on the migrated schema.
    reg.issue_key("acme", role="admin")
    roles = {k.role for k in reg.get_org("acme").keys}  # type: ignore[union-attr]
    assert roles == {"member", "admin"}
    # A second registry opening the migrated store sees the column present.
    reg_b = SQLiteOrgRegistry(db)
    assert reg_b.get_org("acme").keys[0].role == "member"  # type: ignore[union-attr]


def test_resolve_key_meters_usage(tmp_path: Path) -> None:
    """Every successful metered key resolution counts toward the org's
    monthly usage; read-only lookups (record_use=False) do not."""
    for reg in (_registry(tmp_path), _sqlite_registry(tmp_path)):
        _, key = reg.create_org("Acme", org_id="acme")
        org = reg.get_org("acme")
        assert org is not None and org.usage_count == 0

        assert reg.resolve_key(key) == "acme"
        assert reg.resolve_key(key) == "acme"
        org = reg.get_org("acme")
        assert org is not None
        assert org.usage_count == 2
        assert org.usage_period == _usage_period()

        assert reg.resolve_key(key, record_use=False) == "acme"
        org = reg.get_org("acme")
        assert org is not None and org.usage_count == 2


def test_metered_counter_resets_on_new_period(tmp_path: Path) -> None:
    """A stale usage_period resets the counter instead of accumulating
    across months — the quota is per calendar month."""
    for reg in (_registry(tmp_path), _sqlite_registry(tmp_path)):
        _, key = reg.create_org("Acme", org_id="acme")
        if isinstance(reg, SQLiteOrgRegistry):
            reg._conn.execute(
                "UPDATE orgs SET usage_period = '2000-01', usage_count = 9 WHERE org_id = 'acme'"
            )
        else:
            org = reg.get_org("acme")
            assert org is not None
            reg._orgs["acme"] = org.model_copy(update={"usage_period": "2000-01", "usage_count": 9})
        reg.resolve_key(key)
        org = reg.get_org("acme")
        assert org is not None
        assert org.usage_period == _usage_period()
        assert org.usage_count == 1


def test_quota_and_record_metered_request(tmp_path: Path) -> None:
    for reg in (_registry(tmp_path), _sqlite_registry(tmp_path)):
        reg.create_org("Acme", org_id="acme")
        assert reg.set_monthly_quota("acme", 5000).monthly_request_quota == 5000

        reg.record_metered_request("acme")
        reg.record_metered_request("acme")
        org = reg.get_org("acme")
        assert org is not None
        assert org.usage_count == 2
        assert org.usage_period == _usage_period()

        # Unknown orgs meter silently — metering is never a boundary.
        reg.record_metered_request("ghost")

        assert reg.set_monthly_quota("acme", 0).monthly_request_quota == 0
        with pytest.raises(OrgRegistryError):
            reg.set_monthly_quota("acme", -1)
        with pytest.raises(OrgRegistryError):
            reg.set_monthly_quota("ghost", 10)


def test_resolve_key_metered_returns_assigned_slot(tmp_path: Path) -> None:
    """Enforcement needs the slot the request's own increment took — a
    re-read can absorb a competitor's count and deny the wrong request."""
    for reg in (_registry(tmp_path), _sqlite_registry(tmp_path)):
        _, key = reg.create_org("Acme", org_id="acme")
        assert reg.resolve_key_metered(key) == ("acme", 1)
        assert reg.resolve_key_metered(key) == ("acme", 2)
        assert reg.resolve_key_metered("pmk_bogus_key") == (None, 0)
        assert reg.resolve_key_metered(key, record_use=False) == ("acme", 0)
        assert reg.record_metered_request("acme") == 3
        assert reg.record_metered_request("ghost") == 0


def test_file_registry_reloads_external_writes(tmp_path: Path) -> None:
    """A running server's OrgRegistry must see `attestline orgs` CLI writes —
    otherwise its next save would clobber them (quota, roots, keys)."""
    store = tmp_path / "orgs.json"
    server_reg = OrgRegistry(store)
    server_reg.create_org("Acme", org_id="acme")

    cli_reg = OrgRegistry(store)  # a second process's view
    cli_reg.set_monthly_quota("acme", 7)

    org = server_reg.get_org("acme")
    assert org is not None and org.monthly_request_quota == 7
    # And the server's next metered save doesn't clobber the CLI write.
    api_key = cli_reg.issue_key("acme")
    server_reg.resolve_key(api_key)
    org = server_reg.get_org("acme")
    assert org is not None and org.monthly_request_quota == 7


def test_file_metered_save_failure_rolls_back(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A failed _save must not leave the in-memory counter inflated —
    the store and the registry would disagree on the next request."""
    reg = _registry(tmp_path)
    reg.create_org("Acme", org_id="acme")

    def _broken_save() -> None:
        raise OSError("disk full")

    monkeypatch.setattr(reg, "_save", _broken_save)
    with pytest.raises(OSError):
        reg.record_metered_request("acme")
    org = reg.get_org("acme")
    assert org is not None and org.usage_count == 0


def test_seconds_until_next_usage_period_bounds() -> None:
    """Retry-After stays sane: positive, and never longer than the
    longest possible wait (a full month)."""
    secs = seconds_until_next_usage_period()
    assert 0 < secs <= 32 * 24 * 3600


def test_delete_org_removes_record_and_retires_keys(tmp_path: Path) -> None:
    for reg in (_registry(tmp_path), _sqlite_registry(tmp_path)):
        _org, key = reg.create_org("Acme", org_id="acme")
        reg.issue_key("acme", label="ci")
        reg.add_workspace_root("acme", str(tmp_path))
        reg.record_sso_sign_in("acme", "octocat")

        removed = reg.delete_org("acme")
        assert removed is not None and removed.org_id == "acme"
        assert removed.keys  # the returned org shows what was torn down
        assert reg.get_org("acme") is None
        assert reg.resolve_key(key) is None
        assert all(o.org_id != "acme" for o in reg.list_orgs())


def test_delete_org_is_idempotent_and_preserves_siblings(tmp_path: Path) -> None:
    for reg in (_registry(tmp_path), _sqlite_registry(tmp_path)):
        reg.create_org("Acme", org_id="acme")
        _, beta_key = reg.create_org("Beta", org_id="beta")
        reg.delete_org("acme")
        assert reg.delete_org("acme") is None
        beta = reg.get_org("beta")
        assert beta is not None
        assert reg.resolve_key(beta_key) == "beta"
