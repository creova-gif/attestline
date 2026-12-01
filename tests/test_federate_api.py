from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from api.server import create_app
from pmcursor.tenancy import OrgRegistry


def _repo(base: Path, name: str, model_name: str) -> Path:
    root = base / name
    root.mkdir(parents=True)
    (root / "models.py").write_text(
        "from pydantic import BaseModel\n\n"
        f"class {model_name}(BaseModel):\n"
        "    item_id: str\n",
        encoding="utf-8",
    )
    return root


def test_federate_requires_auth_when_token_configured(tmp_path: Path) -> None:
    workspace = tmp_path / "ws"
    workspace.mkdir()
    app = create_app(api_token="sekret", allowed_workspace_root=workspace)
    client = TestClient(app)

    missing = client.post("/v1/federate", json={"repos": {"a": str(workspace)}})
    wrong = client.post(
        "/v1/federate",
        json={"repos": {"a": str(workspace)}},
        headers={"Authorization": "Bearer nope"},
    )

    assert missing.status_code == 401
    assert wrong.status_code == 401


def test_federate_rejects_invalid_alias(tmp_path: Path) -> None:
    workspace = tmp_path / "ws"
    workspace.mkdir()
    app = create_app(allowed_workspace_root=workspace)
    client = TestClient(app)

    for bad in ("../escape", "bad alias", "a/b", "", "x" * 65):
        response = client.post(
            "/v1/federate", json={"repos": {bad: str(workspace)}}
        )
        assert response.status_code == 422, bad


def test_federate_rejects_empty_repos(tmp_path: Path) -> None:
    app = create_app(allowed_workspace_root=tmp_path)
    client = TestClient(app)

    response = client.post("/v1/federate", json={"repos": {}})
    assert response.status_code == 422


def test_federate_merges_alias_prefixed_maps(tmp_path: Path) -> None:
    workspace = tmp_path / "ws"
    repo_a = _repo(workspace, "backend", "Order")
    repo_b = _repo(workspace, "worker", "Job")
    app = create_app(allowed_workspace_root=workspace)
    client = TestClient(app)

    response = client.post(
        "/v1/federate",
        json={"repos": {"api": str(repo_a), "jobs": str(repo_b)}},
    )

    assert response.status_code == 200
    body = response.json()
    paths = {m["name"]: m["file_path"] for m in body["repo_map"]["models"]}
    assert paths == {"Order": "api/models.py", "Job": "jobs/models.py"}
    assert body["drift_report"] is None


def test_federate_with_prd_returns_drift_report(tmp_path: Path) -> None:
    workspace = tmp_path / "ws"
    repo_a = _repo(workspace, "backend", "Order")
    app = create_app(allowed_workspace_root=workspace)
    client = TestClient(app)

    prd = (
        "# Spec\n\nSee `api/models.py:3` for `Order.item_id: str`.\n\n"
        "## Acceptance Criteria\n- Ordered.\n\n"
        "## Out of Scope\n- Nothing.\n\n## Rollback\n- Revert.\n"
    )
    response = client.post(
        "/v1/federate",
        json={
            "repos": {"api": str(repo_a)},
            "prd_markdown": prd,
            "prd_path": "SPEC.md",
        },
    )

    assert response.status_code == 200
    drift = response.json()["drift_report"]
    assert drift is not None
    assert drift["fabricated_citations_count"] == 0


def test_federate_one_bad_root_rejects_all(tmp_path: Path) -> None:
    workspace = tmp_path / "ws"
    good = _repo(workspace, "backend", "Order")
    outside = _repo(tmp_path / "outside", "other", "Leak")
    app = create_app(allowed_workspace_root=workspace)
    client = TestClient(app)

    response = client.post(
        "/v1/federate",
        json={"repos": {"api": str(good), "evil": str(outside)}},
    )

    assert response.status_code == 403


def test_federate_org_key_scoped_to_workspace_roots(tmp_path: Path) -> None:
    registry = OrgRegistry(tmp_path / "orgs.json")
    _, acme_key = registry.create_org("Acme", org_id="acme")
    _, _beta_key = registry.create_org("Beta", org_id="beta")

    acme_root = tmp_path / "acme_ws"
    beta_root = tmp_path / "beta_ws"
    acme_root.mkdir()
    beta_root.mkdir()
    # Re-register workspace roots on the orgs.
    registry.set_workspace_roots("acme", [str(acme_root)])
    registry.set_workspace_roots("beta", [str(beta_root)])

    acme_repo = _repo(acme_root, "backend", "Order")
    beta_repo = _repo(beta_root, "backend", "Secret")

    client = TestClient(create_app(org_registry=registry))
    acme_headers = {"Authorization": f"Bearer {acme_key}"}

    ok = client.post(
        "/v1/federate",
        json={"repos": {"api": str(acme_repo)}},
        headers=acme_headers,
    )
    assert ok.status_code == 200
    assert ok.json()["repo_map"]["models"][0]["file_path"] == "api/models.py"

    denied = client.post(
        "/v1/federate",
        json={"repos": {"api": str(beta_repo)}},
        headers=acme_headers,
    )
    assert denied.status_code == 403


def test_federate_duplicate_alias_path_prefix_collision(tmp_path: Path) -> None:
    # Two aliases may point at the same repo — maps merge under both prefixes.
    workspace = tmp_path / "ws"
    repo = _repo(workspace, "backend", "Order")
    app = create_app(allowed_workspace_root=workspace)
    client = TestClient(app)

    response = client.post(
        "/v1/federate",
        json={"repos": {"a": str(repo), "b": str(repo)}},
    )

    assert response.status_code == 200
    paths = {m["file_path"] for m in response.json()["repo_map"]["models"]}
    assert paths == {"a/models.py", "b/models.py"}


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))
