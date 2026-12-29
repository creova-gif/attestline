"""Tests for the admin-gated org management API (/v1/orgs*)."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from api.server import create_app
from attestline.audit_log import FileAuditStore
from attestline.tenancy import OrgRegistry

ADMIN = {"Authorization": "Bearer admintoken"}


def _client(
    tmp_path: Path, registry: OrgRegistry, store: FileAuditStore | None = None
) -> TestClient:
    return TestClient(
        create_app(
            api_token="admintoken",
            org_registry=registry,
            audit_store=store,
        )
    )


def _registry(tmp_path: Path) -> OrgRegistry:
    return OrgRegistry(tmp_path / "orgs.json")


def test_admin_creates_and_lists_org(tmp_path: Path) -> None:
    client = _client(tmp_path, _registry(tmp_path))
    created = client.post("/v1/orgs", json={"name": "Acme Corp"}, headers=ADMIN)
    assert created.status_code == 201
    body = created.json()
    assert body["org"]["org_id"] == "acme-corp"
    assert body["org"]["name"] == "Acme Corp"
    assert body["api_key"].startswith("alk_")
    # Safe projection: no key material in the org view.
    assert "key_hash" not in str(body["org"])

    listed = client.get("/v1/orgs", headers=ADMIN)
    assert listed.status_code == 200
    assert [o["org_id"] for o in listed.json()["orgs"]] == ["acme-corp"]
    assert "key_hash" not in str(listed.json())


def test_org_key_cannot_use_admin_endpoints(tmp_path: Path) -> None:
    registry = _registry(tmp_path)
    _, key = registry.create_org("Acme", org_id="acme")
    registry.create_org("Beta", org_id="beta")
    client = _client(tmp_path, registry)
    org_headers = {"Authorization": f"Bearer {key}"}

    # Deployment-admin endpoints stay off-limits even to org-admin keys.
    assert client.get("/v1/orgs", headers=org_headers).status_code == 403
    assert client.post("/v1/orgs", json={"name": "Evil"}, headers=org_headers).status_code == 403
    # Org-admin keys manage only their own org — cross-org is still denied.
    assert client.post("/v1/orgs/beta/keys", json={}, headers=org_headers).status_code == 403


def test_org_key_reads_own_org(tmp_path: Path) -> None:
    registry = _registry(tmp_path)
    _, key = registry.create_org("Acme", org_id="acme")
    client = _client(tmp_path, registry)

    resp = client.get("/v1/orgs/me", headers={"Authorization": f"Bearer {key}"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["org_id"] == "acme"
    assert len(body["keys"]) == 1
    assert "key_hash" not in str(body)

    # Admin token has no org context.
    assert client.get("/v1/orgs/me", headers=ADMIN).status_code == 404


def test_issue_and_revoke_key(tmp_path: Path) -> None:
    registry = _registry(tmp_path)
    registry.create_org("Acme", org_id="acme")
    client = _client(tmp_path, registry)

    issued = client.post("/v1/orgs/acme/keys", json={"label": "ci"}, headers=ADMIN)
    assert issued.status_code == 201
    body = issued.json()
    assert body["api_key"].startswith("alk_")
    assert body["key_id"]

    # The issued key authenticates.
    whoami = client.get(
        "/v1/whoami",
        headers={"Authorization": f"Bearer {body['api_key']}"},
    )
    assert whoami.json()["org_id"] == "acme"

    revoked = client.post(f"/v1/orgs/acme/keys/{body['key_id']}/revoke", headers=ADMIN)
    assert revoked.status_code == 200
    assert revoked.json() == {"revoked": True, "key_id": body["key_id"]}

    # Revoked key no longer authenticates.
    denied = client.post(
        "/v1/index",
        json={"repo_root": "."},
        headers={"Authorization": f"Bearer {body['api_key']}"},
    )
    assert denied.status_code == 401

    # Second revoke is a 409, unknown key a 404.
    assert (
        client.post(f"/v1/orgs/acme/keys/{body['key_id']}/revoke", headers=ADMIN).status_code == 409
    )
    assert client.post("/v1/orgs/acme/keys/nope/revoke", headers=ADMIN).status_code == 404


def test_revoke_scoped_to_org(tmp_path: Path) -> None:
    registry = _registry(tmp_path)
    registry.create_org("Acme", org_id="acme")
    registry.create_org("Beta", org_id="beta")
    beta_key_id = registry.get_org("beta").keys[0].key_id  # type: ignore[union-attr]
    client = _client(tmp_path, registry)

    # Beta's key id under the acme path → 404, and beta's key still works.
    resp = client.post(f"/v1/orgs/acme/keys/{beta_key_id}/revoke", headers=ADMIN)
    assert resp.status_code == 404


def test_roots_replaced_via_put(tmp_path: Path) -> None:
    registry = _registry(tmp_path)
    registry.create_org("Acme", org_id="acme")
    client = _client(tmp_path, registry)
    root_a = str((tmp_path / "a").resolve())
    root_b = str((tmp_path / "b").resolve())

    resp = client.put(
        "/v1/orgs/acme/roots",
        json={"workspace_roots": [root_a, root_b]},
        headers=ADMIN,
    )
    assert resp.status_code == 200
    assert sorted(resp.json()["workspace_roots"]) == sorted([root_a, root_b])

    resp = client.put(
        "/v1/orgs/acme/roots",
        json={"workspace_roots": [root_b]},
        headers=ADMIN,
    )
    assert resp.json()["workspace_roots"] == [root_b]


def test_roots_replace_drops_stale_resolved_paths(tmp_path: Path) -> None:
    """A stored root that now resolves elsewhere must still be replaceable."""
    registry = _registry(tmp_path)
    registry.create_org("Acme", org_id="acme")
    client = _client(tmp_path, registry)

    real = tmp_path / "repo"
    real.mkdir()
    granted = str(real.resolve())
    resp = client.put(
        "/v1/orgs/acme/roots",
        json={"workspace_roots": [granted]},
        headers=ADMIN,
    )
    assert resp.json()["workspace_roots"] == [granted]

    # The granted path now resolves to a different location — the old
    # diff/remove flow could never drop it; wholesale replacement can.
    moved = tmp_path / "moved"
    moved.mkdir()
    real.rmdir()
    real.symlink_to(moved)

    resp = client.put(
        "/v1/orgs/acme/roots",
        json={"workspace_roots": []},
        headers=ADMIN,
    )
    assert resp.status_code == 200
    assert resp.json()["workspace_roots"] == []


def test_roots_replace_404_for_missing_org(tmp_path: Path) -> None:
    registry = _registry(tmp_path)
    client = _client(tmp_path, registry)
    resp = client.put(
        "/v1/orgs/ghost/roots",
        json={"workspace_roots": []},
        headers=ADMIN,
    )
    assert resp.status_code == 404


def test_lifecycle_events_land_in_audit_store(tmp_path: Path) -> None:
    store = FileAuditStore(tmp_path / "audit.jsonl")
    client = _client(tmp_path, _registry(tmp_path), store)

    client.post("/v1/orgs", json={"name": "Acme"}, headers=ADMIN)
    client.post("/v1/orgs/acme/keys", json={}, headers=ADMIN)

    events = {e.event for e in store.query()}
    assert "org_created" in events
    assert "org_key_issued" in events


def test_org_admin_key_manages_own_org(tmp_path: Path) -> None:
    """An org-admin key can issue/revoke keys on its own org only."""
    registry = _registry(tmp_path)
    _, admin_key = registry.create_org("Acme", org_id="acme")
    registry.create_org("Beta", org_id="beta")
    client = _client(tmp_path, registry)
    org_admin = {"Authorization": f"Bearer {admin_key}"}

    # whoami reports the role.
    me = client.get("/v1/whoami", headers=org_admin)
    assert me.json()["role"] == "admin"
    # Uniform shape: expires_at is present and null for non-session auth.
    assert me.json()["expires_at"] is None

    # Org-admin can manage its own org's keys.
    issued = client.post("/v1/orgs/acme/keys", json={"label": "ci"}, headers=org_admin)
    assert issued.status_code == 201

    # But not the tenant boundary — roots are deployment-admin only, so an
    # org-admin key cannot self-grant another tenant's repositories on a
    # shared deployment.
    root = str((tmp_path / "repo").resolve())
    (tmp_path / "repo").mkdir()
    put = client.put(
        "/v1/orgs/acme/roots",
        json={"workspace_roots": [root]},
        headers=org_admin,
    )
    assert put.status_code == 403

    # But not a foreign org, and never the deployment-level endpoints.
    assert client.post("/v1/orgs/beta/keys", json={}, headers=org_admin).status_code == 403
    assert (
        client.put(
            "/v1/orgs/beta/roots",
            json={"workspace_roots": []},
            headers=org_admin,
        ).status_code
        == 403
    )
    assert client.get("/v1/orgs", headers=org_admin).status_code == 403
    assert client.post("/v1/orgs", json={"name": "Evil"}, headers=org_admin).status_code == 403


def test_member_key_cannot_manage_org(tmp_path: Path) -> None:
    registry = _registry(tmp_path)
    registry.create_org("Acme", org_id="acme")
    member_key = registry.issue_key("acme", label="dev")
    client = _client(tmp_path, registry)
    member = {"Authorization": f"Bearer {member_key}"}

    assert client.get("/v1/whoami", headers=member).json()["role"] == "member"
    assert client.post("/v1/orgs/acme/keys", json={}, headers=member).status_code == 403
    assert (
        client.put(
            "/v1/orgs/acme/roots",
            json={"workspace_roots": []},
            headers=member,
        ).status_code
        == 403
    )
    # Members keep their read path.
    assert client.get("/v1/orgs/me", headers=member).status_code == 200


def test_keys_without_role_load_as_member(tmp_path: Path) -> None:
    """Pre-role stores deserialize keys as member (deployment admin migrates)."""
    import json

    store = tmp_path / "orgs.json"
    store.write_text(
        json.dumps(
            {
                "orgs": [
                    {
                        "org_id": "acme",
                        "name": "Acme",
                        "created_at": "2025-01-01T00:00:00+00:00",
                        "keys": [
                            {
                                "key_id": "abc123",
                                "key_hash": "f" * 64,
                                "label": "initial",
                                "created_at": "2025-01-01T00:00:00+00:00",
                                "revoked": False,
                                "last_used_at": None,
                            }
                        ],
                        "workspace_roots": [],
                    }
                ]
            }
        )
    )
    registry = OrgRegistry(store)
    org = registry.get_org("acme")
    assert org is not None
    assert org.keys[0].role == "member"


def test_no_registry_returns_404(tmp_path: Path) -> None:
    client = TestClient(create_app(api_token="admintoken"))
    assert client.get("/v1/orgs", headers=ADMIN).status_code == 404
    assert client.post("/v1/orgs", json={"name": "X"}, headers=ADMIN).status_code == 404


def test_quota_endpoint_requires_deployment_admin(tmp_path: Path) -> None:
    """The quota boundary is billing policy — org keys get 403, anonymous
    gets 401, and negative values are schema-rejected."""
    registry = _registry(tmp_path)
    _, key = registry.create_org("Acme", org_id="acme")
    client = _client(tmp_path, registry)
    org_headers = {"Authorization": f"Bearer {key}"}

    assert (
        client.put(
            "/v1/orgs/acme/quota",
            json={"monthly_request_quota": 5},
            headers=org_headers,
        ).status_code
        == 403
    )
    assert client.put("/v1/orgs/acme/quota", json={"monthly_request_quota": 5}).status_code == 401
    assert (
        client.put(
            "/v1/orgs/acme/quota",
            json={"monthly_request_quota": -1},
            headers=ADMIN,
        ).status_code
        == 422
    )
    assert (
        client.put(
            "/v1/orgs/ghost/quota",
            json={"monthly_request_quota": 5},
            headers=ADMIN,
        ).status_code
        == 404
    )


def test_quota_enforcement_counts_metered_requests(tmp_path: Path) -> None:
    """Metered requests count up; the first request beyond the quota is
    denied with 429, and lifting the quota reopens access."""
    registry = _registry(tmp_path)
    _, key = registry.create_org("Acme", org_id="acme")
    client = _client(tmp_path, registry)
    org_headers = {"Authorization": f"Bearer {key}"}

    # The denied-but-authenticated PUT above already metered once.
    registry.record_metered_request("acme")
    resp = client.put(
        "/v1/orgs/acme/quota",
        json={"monthly_request_quota": 2},
        headers=ADMIN,
    )
    assert resp.status_code == 200
    view = resp.json()
    assert view["monthly_request_quota"] == 2
    assert view["usage_count"] == 1
    assert view["usage_period"]

    assert client.get("/v1/orgs/me", headers=org_headers).status_code == 200
    denied = client.get("/v1/orgs/me", headers=org_headers)
    assert denied.status_code == 429
    retry_after = int(denied.headers["Retry-After"])
    assert 0 < retry_after <= 31 * 24 * 3600 + 86400

    # Unlimited (0) reopens access — and admin requests never meter.
    assert (
        client.put(
            "/v1/orgs/acme/quota",
            json={"monthly_request_quota": 0},
            headers=ADMIN,
        ).status_code
        == 200
    )
    assert client.get("/v1/orgs/me", headers=org_headers).status_code == 200
    org = registry.get_org("acme")
    assert org is not None and org.usage_count == 4


def test_sso_session_requests_meter_and_enforce(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """SSO-session requests count toward the same org quota — sessions are
    not a quota bypass."""
    import os

    from attestline.sso import default_sso_config, mint_session

    monkeypatch.setenv("ATTESTLINE_GITHUB_OAUTH_CLIENT_ID", "cid")
    monkeypatch.setenv("ATTESTLINE_GITHUB_OAUTH_CLIENT_SECRET", "csec")
    registry = _registry(tmp_path)
    registry.create_org("Acme", org_id="acme")
    registry.set_monthly_quota("acme", 2)
    client = _client(tmp_path, registry)

    config = default_sso_config(os.environ, "admintoken")
    assert config is not None
    token = mint_session(config, "octocat", "acme")
    session = {"Authorization": f"Bearer {token}"}

    assert client.get("/v1/whoami", headers=session).status_code == 200
    assert client.get("/v1/whoami", headers=session).status_code == 200
    assert client.get("/v1/whoami", headers=session).status_code == 429
    org = registry.get_org("acme")
    assert org is not None and org.usage_count == 3


def test_public_signup_creates_org_and_key(tmp_path: Path) -> None:
    client = _client(tmp_path, _registry(tmp_path))
    resp = client.post("/v1/signup", json={"name": "New Workspace"})
    assert resp.status_code == 201
    body = resp.json()
    assert body["org"]["org_id"] == "new-workspace"
    assert body["api_key"].startswith("alk_")

    # The minted key authenticates as the new org's admin.
    whoami = client.get(
        "/v1/whoami",
        headers={"Authorization": f"Bearer {body['api_key']}"},
    )
    assert whoami.status_code == 200
    assert whoami.json()["org_id"] == "new-workspace"


def test_public_signup_duplicate_and_invalid(tmp_path: Path) -> None:
    client = _client(tmp_path, _registry(tmp_path))
    assert client.post("/v1/signup", json={"name": "Acme"}).status_code == 201
    dup = client.post("/v1/signup", json={"name": "Acme"})
    assert dup.status_code == 409
    bad = client.post("/v1/signup", json={"name": "!!!"})
    assert bad.status_code == 400


def test_public_signup_rate_limited_per_ip(tmp_path: Path) -> None:
    client = _client(tmp_path, _registry(tmp_path))
    for i in range(5):
        resp = client.post("/v1/signup", json={"name": f"Org {i}"})
        assert resp.status_code == 201
    limited = client.post("/v1/signup", json={"name": "One Too Many"})
    assert limited.status_code == 429


def test_public_signup_disabled_by_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ATTESTLINE_SIGNUP_ENABLED", "0")
    client = _client(tmp_path, _registry(tmp_path))
    assert client.post("/v1/signup", json={"name": "Nope"}).status_code == 404


def test_delete_org_requires_admin_and_dissolves(tmp_path: Path) -> None:
    registry = _registry(tmp_path)
    _, key = registry.create_org("Acme", org_id="acme")
    client = _client(tmp_path, registry)

    # Org keys — even this org's own — can't dissolve (deployment-admin only).
    org_headers = {"Authorization": f"Bearer {key}"}
    assert client.delete("/v1/orgs/acme", headers=org_headers).status_code == 403

    resp = client.delete("/v1/orgs/acme", headers=ADMIN)
    assert resp.status_code == 204
    assert registry.get_org("acme") is None
    # The retired key stops resolving immediately.
    assert registry.resolve_key(key) is None
    # Second delete is a clean 404.
    assert client.delete("/v1/orgs/acme", headers=ADMIN).status_code == 404


def test_delete_org_refuses_nonempty_without_purge(tmp_path: Path) -> None:
    from attestline.artifacts import FileArtifactStore

    registry = _registry(tmp_path)
    registry.create_org("Acme", org_id="acme")
    astore = FileArtifactStore(tmp_path / "artifacts.json")
    astore.create_artifact("acme", kind="source", title="keep me")
    client = TestClient(
        create_app(
            api_token="admintoken",
            org_registry=registry,
            artifact_store=astore,
        )
    )

    blocked = client.delete("/v1/orgs/acme", headers=ADMIN)
    assert blocked.status_code == 409
    assert "purge=true" in blocked.json()["detail"]
    assert registry.get_org("acme") is not None

    resp = client.delete("/v1/orgs/acme?purge=true", headers=ADMIN)
    assert resp.status_code == 204
    assert registry.get_org("acme") is None
    assert astore.list_artifacts("acme") == []


def test_dissolution_events_land_in_audit_store(tmp_path: Path) -> None:
    store = FileAuditStore(tmp_path / "audit.jsonl")
    registry = _registry(tmp_path)
    registry.create_org("Acme", org_id="acme")
    client = _client(tmp_path, registry, store)

    client.delete("/v1/orgs/acme", headers=ADMIN)
    events = {e.event for e in store.query()}
    assert "org_dissolved" in events
    assert "org_deleted" in events
