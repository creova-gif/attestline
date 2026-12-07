from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from api.server import create_app
from attestline.checklists import EdgeCaseChecklist
from attestline.cli import main as cli_main
from attestline.models import SemanticDriftReport
from attestline.tickets import TicketSyncReport


def _create_sample_repo(base: Path) -> Path:
    app_dir = base / "app"
    app_dir.mkdir(parents=True, exist_ok=True)
    (app_dir / "models.py").write_text(
        "from pydantic import BaseModel\n\n"
        "class Order(BaseModel):\n"
        "    order_id: str\n"
        "    total_cents: int\n",
        encoding="utf-8",
    )
    return base


def _sample_prd() -> str:
    return (
        "# Order PRD\n\n"
        "Backed by `app/models.py:3`.\n\n"
        "## Contracts\n"
        "- `Order.order_id: str`\n"
        "- `Order.total_cents: int`\n\n"
        "## Acceptance Criteria\n"
        "1. `protects=order schema; fails_when=missing field; no_claim=payment gateway`\n\n"
        "## Out of Scope\n"
        "- Refunds.\n\n"
        "## Rollback Plan\n"
        "- Revert schema change.\n"
    )


def _payload_for_endpoint(endpoint: str, repo_root: Path) -> dict[str, Any]:
    if endpoint == "/v1/tickets/audit":
        return {
            "ticket_id": "ENG-42",
            "title": "Order schema",
            "description": _sample_prd(),
            "provider": "linear",
            "repo_root": str(repo_root),
        }
    if endpoint == "/v1/checklist":
        return {
            "repo_root": str(repo_root),
            "prd_markdown": _sample_prd(),
        }
    if endpoint == "/v1/canvas":
        return {
            "prd_markdown": _sample_prd(),
            "repo_root": str(repo_root),
            "prd_path": "PRD.md",
        }
    if endpoint == "/v1/semantic-audit":
        return {
            "prd_markdown": _sample_prd(),
            "repo_root": str(repo_root),
            "prd_path": "PRD.md",
        }
    if endpoint == "/v1/agent/run":
        return {
            "workflow": "release-check",
            "prd_markdown": _sample_prd(),
            "repo_root": str(repo_root),
            "prd_path": "PRD.md",
            "offline": True,
        }
    if endpoint == "/v1/scope-coverage":
        return {
            "prd_markdown": _sample_prd(),
            "repo_root": str(repo_root),
        }
    raise ValueError(f"Unsupported endpoint: {endpoint}")


@pytest.mark.parametrize(
    "endpoint",
    [
        "/v1/tickets/audit",
        "/v1/checklist",
        "/v1/canvas",
        "/v1/semantic-audit",
        "/v1/agent/run",
        "/v1/scope-coverage",
    ],
)
def test_endpoint_requires_api_token_returns_401(tmp_path: Path, endpoint: str) -> None:
    repo_root = _create_sample_repo(tmp_path)
    app = create_app(api_token="top-secret-token")
    client = TestClient(app)
    payload = _payload_for_endpoint(endpoint, repo_root)

    missing_response = client.post(endpoint, json=payload)
    wrong_response = client.post(
        endpoint,
        json=payload,
        headers={"Authorization": "Bearer wrong-token"},
    )

    assert missing_response.status_code == 401
    assert wrong_response.status_code == 401


@pytest.mark.parametrize(
    "endpoint",
    [
        "/v1/tickets/audit",
        "/v1/checklist",
        "/v1/canvas",
        "/v1/semantic-audit",
        "/v1/agent/run",
        "/v1/scope-coverage",
    ],
)
def test_endpoint_escaping_workspace_returns_403(tmp_path: Path, endpoint: str) -> None:
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    outside = _create_sample_repo(tmp_path / "outside")
    app = create_app(allowed_workspace_root=workspace)
    client = TestClient(app)
    payload = _payload_for_endpoint(endpoint, outside)

    response = client.post(endpoint, json=payload)

    assert response.status_code == 403


@pytest.mark.parametrize(
    "endpoint",
    [
        "/v1/tickets/audit",
        "/v1/checklist",
        "/v1/canvas",
        "/v1/semantic-audit",
        "/v1/agent/run",
        "/v1/scope-coverage",
    ],
)
def test_endpoint_missing_repo_root_returns_404(tmp_path: Path, endpoint: str) -> None:
    app = create_app()
    client = TestClient(app)
    payload = _payload_for_endpoint(endpoint, tmp_path / "does-not-exist")

    response = client.post(endpoint, json=payload)

    assert response.status_code == 404


def test_tickets_audit_endpoint_returns_200(tmp_path: Path) -> None:
    repo_root = _create_sample_repo(tmp_path)
    app = create_app(api_token="secret-token", allowed_workspace_root=tmp_path)
    client = TestClient(app)

    response = client.post(
        "/v1/tickets/audit",
        json=_payload_for_endpoint("/v1/tickets/audit", repo_root),
        headers={"X-Attestline-Token": "secret-token"},
    )

    assert response.status_code == 200
    report = TicketSyncReport.model_validate(response.json())
    assert report.ticket_id == "ENG-42"
    assert report.provider == "linear"
    assert report.drift_report.status == "DONE"
    assert "ENG-42" in report.comment_markdown


def test_checklist_endpoint_returns_200(tmp_path: Path) -> None:
    repo_root = _create_sample_repo(tmp_path)
    app = create_app(api_token="secret-token", allowed_workspace_root=tmp_path)
    client = TestClient(app)

    response = client.post(
        "/v1/checklist",
        json=_payload_for_endpoint("/v1/checklist", repo_root),
        headers={"Authorization": "Bearer secret-token"},
    )

    assert response.status_code == 200
    checklist = EdgeCaseChecklist.model_validate(response.json())
    assert checklist.total_items == len(checklist.items)
    assert checklist.p0_count >= 0
    assert checklist.markdown.strip() != ""


def test_canvas_endpoint_returns_200_html(tmp_path: Path) -> None:
    repo_root = _create_sample_repo(tmp_path)
    app = create_app(api_token="secret-token", allowed_workspace_root=tmp_path)
    client = TestClient(app)

    response = client.post(
        "/v1/canvas",
        json=_payload_for_endpoint("/v1/canvas", repo_root),
        headers={"Authorization": "Bearer secret-token"},
    )

    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    assert "<html" in response.text.lower()
    assert "Order PRD" in response.text


def test_semantic_audit_endpoint_returns_200(tmp_path: Path) -> None:
    repo_root = _create_sample_repo(tmp_path)
    app = create_app(api_token="secret-token", allowed_workspace_root=tmp_path)
    client = TestClient(app)

    response = client.post(
        "/v1/semantic-audit",
        json={
            "prd_markdown": "# PRD\n\nThe service must verify every cited file:line.",
            "repo_root": str(repo_root),
            "prd_path": "PRD.md",
            "offline": True,
        },
        headers={"Authorization": "Bearer secret-token"},
    )

    assert response.status_code == 200
    report = SemanticDriftReport.model_validate(response.json())
    assert report.method == "deterministic"
    assert len(report.claims) == 1
    assert report.claims[0].verdict == "unknown"


def test_cli_checklist_stdout_and_json(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    repo_root = _create_sample_repo(tmp_path)

    exit_code_md = cli_main(["checklist", "--repo", str(repo_root)])
    captured_md = capsys.readouterr()
    assert exit_code_md == 0
    assert captured_md.out.strip() != ""

    exit_code_json = cli_main(["checklist", "--repo", str(repo_root), "--json"])
    captured_json = capsys.readouterr()
    assert exit_code_json == 0
    checklist = EdgeCaseChecklist.model_validate_json(captured_json.out)
    assert checklist.total_items == len(checklist.items)


def test_cli_checklist_prd_and_output_file(tmp_path: Path) -> None:
    repo_root = _create_sample_repo(tmp_path)
    prd_file = tmp_path / "PRD.md"
    prd_file.write_text(_sample_prd(), encoding="utf-8")
    out_file = tmp_path / "nested" / "checklist.md"

    exit_code = cli_main(
        [
            "checklist",
            "--repo",
            str(repo_root),
            "--prd",
            str(prd_file),
            "--output",
            str(out_file),
        ]
    )

    assert exit_code == 0
    assert out_file.is_file()
    assert out_file.read_text(encoding="utf-8").strip() != ""


def test_cli_checklist_missing_repo_or_prd_returns_2(tmp_path: Path) -> None:
    repo_root = _create_sample_repo(tmp_path)

    assert cli_main(["checklist", "--repo", str(tmp_path / "missing")]) == 2
    assert (
        cli_main(
            [
                "checklist",
                "--repo",
                str(repo_root),
                "--prd",
                str(tmp_path / "missing.md"),
            ]
        )
        == 2
    )


def test_agent_run_release_check_returns_200(tmp_path: Path) -> None:
    repo_root = _create_sample_repo(tmp_path)
    app = create_app(api_token="secret-token", allowed_workspace_root=tmp_path)
    client = TestClient(app)

    response = client.post(
        "/v1/agent/run",
        json=_payload_for_endpoint("/v1/agent/run", repo_root),
        headers={"Authorization": "Bearer secret-token"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["workflow"] == "release-check"
    step_ids = [step["id"] for step in body["steps"]]
    assert step_ids == [
        "drift-audit",
        "edge-cases",
        "scope-coverage",
        "pm-summary",
    ]
    assert all(step["status"] == "done" for step in body["steps"])
    assert body["ship_recommendation"] in {"ship", "ship_with_notes", "hold"}
    assert body["artifacts"]["findings_count"] >= 0


def test_agent_run_spec_review_returns_200(tmp_path: Path) -> None:
    repo_root = _create_sample_repo(tmp_path)
    app = create_app(api_token="secret-token", allowed_workspace_root=tmp_path)
    client = TestClient(app)

    payload = _payload_for_endpoint("/v1/agent/run", repo_root)
    payload["workflow"] = "spec-review"

    response = client.post(
        "/v1/agent/run",
        json=payload,
        headers={"Authorization": "Bearer secret-token"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["workflow"] == "spec-review"
    step_ids = [step["id"] for step in body["steps"]]
    assert step_ids == ["drift-audit", "fix-prd", "pm-summary"]
    assert all(step["status"] == "done" for step in body["steps"])


def test_agent_run_rejects_unknown_workflow(tmp_path: Path) -> None:
    repo_root = _create_sample_repo(tmp_path)
    app = create_app(api_token="secret-token", allowed_workspace_root=tmp_path)
    client = TestClient(app)

    payload = _payload_for_endpoint("/v1/agent/run", repo_root)
    payload["workflow"] = "not-a-workflow"

    response = client.post(
        "/v1/agent/run",
        json=payload,
        headers={"Authorization": "Bearer secret-token"},
    )

    assert response.status_code == 422


def test_scope_coverage_returns_per_contract_items(tmp_path: Path) -> None:
    repo_root = _create_sample_repo(tmp_path)
    app = create_app(api_token="secret-token", allowed_workspace_root=tmp_path)
    client = TestClient(app)

    response = client.post(
        "/v1/scope-coverage",
        json=_payload_for_endpoint("/v1/scope-coverage", repo_root),
        headers={"Authorization": "Bearer secret-token"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["total_repo_contracts"] == len(body["items"])
    assert (
        body["covered_contracts"] + sum(1 for item in body["items"] if not item["covered"])
        == body["total_repo_contracts"]
    )
    kinds = {item["contract_kind"] for item in body["items"]}
    assert "model" in kinds
    # The sample PRD references the Order model, so it must be covered.
    order = next(i for i in body["items"] if i["name"] == "Order")
    assert order["covered"] is True
    assert order["citation"].endswith(".py:3")


def test_repo_file_returns_file_content(tmp_path: Path) -> None:
    repo_root = _create_sample_repo(tmp_path)
    app = create_app(api_token="secret-token", allowed_workspace_root=tmp_path)
    client = TestClient(app)

    response = client.get(
        "/v1/repo/file",
        params={"repo_root": str(repo_root), "path": "app/models.py"},
        headers={"Authorization": "Bearer secret-token"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["path"] == "app/models.py"
    assert "class Order" in body["content"]


def test_repo_file_rejects_traversal(tmp_path: Path) -> None:
    repo_root = _create_sample_repo(tmp_path)
    app = create_app(api_token="secret-token", allowed_workspace_root=tmp_path)
    client = TestClient(app)

    response = client.get(
        "/v1/repo/file",
        params={"repo_root": str(repo_root), "path": "../outside.txt"},
        headers={"Authorization": "Bearer secret-token"},
    )

    assert response.status_code == 422


def test_repo_file_missing_path_422_and_missing_file_404(tmp_path: Path) -> None:
    repo_root = _create_sample_repo(tmp_path)
    app = create_app(api_token="secret-token", allowed_workspace_root=tmp_path)
    client = TestClient(app)
    headers = {"Authorization": "Bearer secret-token"}

    no_path = client.get("/v1/repo/file", params={"repo_root": str(repo_root)}, headers=headers)
    assert no_path.status_code == 422

    missing = client.get(
        "/v1/repo/file",
        params={"repo_root": str(repo_root), "path": "app/nope.py"},
        headers=headers,
    )
    assert missing.status_code == 404


def test_repo_file_requires_auth(tmp_path: Path) -> None:
    repo_root = _create_sample_repo(tmp_path)
    app = create_app(api_token="secret-token", allowed_workspace_root=tmp_path)
    client = TestClient(app)

    response = client.get(
        "/v1/repo/file",
        params={"repo_root": str(repo_root), "path": "app/models.py"},
    )

    assert response.status_code == 401


def test_plugin_inspect_returns_targets_and_components(tmp_path: Path) -> None:
    repo_root = _create_sample_repo(tmp_path)
    (repo_root / ".cursor-plugin").mkdir()
    (repo_root / ".cursor-plugin" / "plugin.json").write_text(
        '{"name": "demo", "version": "1.0.0", "description": "Demo plugin",'
        ' "skills": "./skills/", "agents": "./agents/", "rules": "./rules/"}',
        encoding="utf-8",
    )
    (repo_root / ".claude-plugin").mkdir()
    (repo_root / ".claude-plugin" / "plugin.json").write_text(
        '{"name": "demo", "version": "1.0.0", "skills": "./skills/"}',
        encoding="utf-8",
    )
    skill_dir = repo_root / "skills" / "pm-demo"
    skill_dir.mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text(
        "---\nname: pm-demo\ndescription: Demo skill\n---\n\n# Demo\n",
        encoding="utf-8",
    )
    agents_dir = repo_root / "agents"
    agents_dir.mkdir()
    (agents_dir / "reviewer.md").write_text(
        "---\nname: reviewer\ndescription: Reviews PRs\n---\n\n# Reviewer\n",
        encoding="utf-8",
    )
    rules_dir = repo_root / "rules"
    rules_dir.mkdir()
    (rules_dir / "standards.mdc").write_text(
        "---\ndescription: Standards\n---\n\n# Standards\n",
        encoding="utf-8",
    )
    app = create_app(api_token="secret-token", allowed_workspace_root=tmp_path)
    client = TestClient(app)

    response = client.get(
        "/v1/plugin/inspect",
        params={"repo_root": str(repo_root)},
        headers={"Authorization": "Bearer secret-token"},
    )

    assert response.status_code == 200
    body = response.json()
    targets = {t["target"]: t for t in body["targets"]}
    assert targets["cursor"]["exists"] is True
    assert targets["cursor"]["name"] == "demo"
    assert targets["claude"]["exists"] is True
    kinds = {c["kind"] for c in body["components"]}
    assert kinds == {"skill", "agent", "rule"}
    skill = next(c for c in body["components"] if c["kind"] == "skill")
    assert skill["name"] == "pm-demo"
    assert skill["description"] == "Demo skill"
    assert body["valid"] is True


def test_plugin_inspect_missing_manifests(tmp_path: Path) -> None:
    repo_root = _create_sample_repo(tmp_path)
    app = create_app(api_token="secret-token", allowed_workspace_root=tmp_path)
    client = TestClient(app)

    response = client.get(
        "/v1/plugin/inspect",
        params={"repo_root": str(repo_root)},
        headers={"Authorization": "Bearer secret-token"},
    )

    assert response.status_code == 200
    body = response.json()
    assert all(not t["exists"] for t in body["targets"])
    assert body["components"] == []
    assert body["valid"] is False


def test_mcp_tools_lists_advertised_tools(tmp_path: Path) -> None:
    _create_sample_repo(tmp_path)
    app = create_app(api_token="secret-token", allowed_workspace_root=tmp_path)
    client = TestClient(app)
    headers = {"Authorization": "Bearer secret-token"}

    response = client.get("/v1/mcp/tools", headers=headers)

    assert response.status_code == 200
    body = response.json()
    names = {t["name"] for t in body["tools"]}
    assert body["count"] == len(body["tools"])
    assert "attestline_index" in names
    assert "attestline_drift" in names
    assert all(t["description"] for t in body["tools"])

    unauth = client.get("/v1/mcp/tools")
    assert unauth.status_code == 401
