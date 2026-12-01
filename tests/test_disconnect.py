from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from api.server import create_app
from pmcursor.mcp_server import RepoIndexCache
from pmcursor.tenancy import OrgRegistry


def _client(
    tmp_path: Path,
    *,
    api_token: str | None = None,
    cache: RepoIndexCache | None = None,
) -> tuple[TestClient, OrgRegistry]:
    registry = OrgRegistry(tmp_path / "orgs.json")
    registry.create_org("Acme", org_id="acme")
    registry.set_workspace_roots("acme", [str(tmp_path / "ws")])
    (tmp_path / "ws").mkdir(exist_ok=True)
    app = create_app(
        api_token=api_token,
        org_registry=registry,
        repo_cache=cache,
    )
    return TestClient(app), registry


def _repo(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    (path / "models.py").write_text(
        "from pydantic import BaseModel\n\nclass Order(BaseModel):\n    oid: str\n",
        encoding="utf-8",
    )
    return path


def test_disconnect_requires_auth(tmp_path: Path) -> None:
    client, _registry = _client(tmp_path, api_token="sekret")
    missing = client.post(
        "/v1/orgs/acme/roots/remove", json={"root": str(tmp_path / "ws")}
    )
    assert missing.status_code == 401


def test_org_admin_can_disconnect_own_root(tmp_path: Path) -> None:
    client, registry = _client(tmp_path)
    _, admin_key = registry.create_org("Acme2", org_id="acme2")
    # create_org's first key is admin — issue a second admin for acme.
    admin_key_acme = registry.issue_key("acme", label="boss", role="admin")
    member_key = registry.issue_key("acme", label="dev", role="member")

    headers = {"Authorization": f"Bearer {admin_key_acme}"}
    response = client.post(
        "/v1/orgs/acme/roots/remove",
        json={"root": str(tmp_path / "ws")},
        headers=headers,
    )

    assert response.status_code == 200
    body = response.json()
    assert body["workspace_roots"] == []

    # Member keys cannot narrow the tenant boundary either.
    denied = client.post(
        "/v1/orgs/acme/roots/remove",
        json={"root": str(tmp_path / "ws")},
        headers={"Authorization": f"Bearer {member_key}"},
    )
    assert denied.status_code == 403

    # A foreign org's admin cannot touch acme.
    foreign = client.post(
        "/v1/orgs/acme/roots/remove",
        json={"root": str(tmp_path / "ws")},
        headers={"Authorization": f"Bearer {admin_key}"},
    )
    assert foreign.status_code == 403


def test_disconnect_missing_root_is_400_and_unknown_org_404(
    tmp_path: Path,
) -> None:
    client, registry = _client(tmp_path)
    admin_key = registry.issue_key("acme", label="boss", role="admin")
    headers = {"Authorization": f"Bearer {admin_key}"}

    missing = client.post(
        "/v1/orgs/acme/roots/remove",
        json={"root": str(tmp_path / "never-added")},
        headers=headers,
    )
    assert missing.status_code == 400

    unknown = client.post(
        "/v1/orgs/ghost/roots/remove",
        json={"root": str(tmp_path / "ws")},
        headers=headers,
    )
    assert unknown.status_code == 403  # foreign org admin

    # Deployment admin token reaches any org.
    admin_client = TestClient(create_app(api_token="sekret", org_registry=registry))
    nope = admin_client.post(
        "/v1/orgs/ghost/roots/remove",
        json={"root": str(tmp_path / "ws")},
        headers={"Authorization": "Bearer sekret"},
    )
    assert nope.status_code == 404


def test_disconnect_purges_cached_index(tmp_path: Path) -> None:
    cache = RepoIndexCache()
    client, registry = _client(tmp_path, cache=cache)
    admin_key = registry.issue_key("acme", label="boss", role="admin")
    headers = {"Authorization": f"Bearer {admin_key}"}
    repo = _repo(tmp_path / "ws" / "backend")

    indexed = client.post(
        "/v1/index", json={"repo_root": str(repo)}, headers=headers
    )
    assert indexed.status_code == 200
    assert cache.size == 1

    removed = client.post(
        "/v1/orgs/acme/roots/remove",
        json={"root": str(tmp_path / "ws")},
        headers=headers,
    )
    assert removed.status_code == 200
    assert cache.size == 0

    # Re-adding the root re-indexes rather than serving a stale map.
    registry.set_workspace_roots("acme", [str(tmp_path / "ws")])
    again = client.post(
        "/v1/index", json={"repo_root": str(repo)}, headers=headers
    )
    assert again.status_code == 200
    assert cache.misses >= 2


def test_disconnect_empty_root_rejected(tmp_path: Path) -> None:
    client, registry = _client(tmp_path)
    admin_key = registry.issue_key("acme", label="boss", role="admin")
    response = client.post(
        "/v1/orgs/acme/roots/remove",
        json={"root": ""},
        headers={"Authorization": f"Bearer {admin_key}"},
    )
    assert response.status_code == 422


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))
