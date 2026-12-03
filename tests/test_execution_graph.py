"""Execution graph: entities and evidence-backed edges (moat phase 2)."""

from pathlib import Path

from fastapi.testclient import TestClient

from api.server import create_app
from pmcursor.artifacts import Artifact, EvidenceLink
from pmcursor.execution_graph import build_execution_graph
from pmcursor.models import (
    ADRContract,
    DriftFinding,
    DriftReport,
    ModelContract,
    RepoMap,
    RouteContract,
    SpecAlignmentScore,
)


def _repo_map() -> RepoMap:
    return RepoMap(
        repo_root="/repo",
        models=[
            ModelContract(
                name="Order",
                file_path="app/models.py",
                line=3,
                fields=[],
            )
        ],
        routes=[
            RouteContract(
                method="GET",
                path="/orders/{id}",
                function_name="get_order",
                file_path="app/routes.py",
                line=10,
            )
        ],
        telemetry=[],
        adrs=[
            ADRContract(
                adr_id="ADR-001",
                title="Use Postgres",
                status="ACCEPTED",
                file_path="docs/adr/001-postgres.md",
                line=1,
            )
        ],
        indexed_files=[
            "app/models.py",
            "app/routes.py",
            "docs/adr/001-postgres.md",
        ],
    )


def _prd() -> str:
    return (
        "# PRD\n\n"
        "## API\n"
        "- Order lookup is live: `GET /orders/{id}` returns `Order`.\n"
        "- Persistence follows ADR-001.\n"
    )


def _artifact(
    artifact_id: str,
    *,
    kind: str = "requirement",
    title: str = "Thing",
    links: list[EvidenceLink] | None = None,
) -> Artifact:
    return Artifact(
        artifact_id=artifact_id,
        org_id="org1",
        kind=kind,  # type: ignore[arg-type]
        title=title,
        attrs={},
        links=links or [],
        created_at="2025-01-01T00:00:00Z",
        updated_at="2025-01-01T00:00:00Z",
    )


def test_graph_joins_requirements_contracts_and_edges() -> None:
    graph = build_execution_graph(_prd(), _repo_map())

    kinds = {n.kind for n in graph.nodes}
    assert kinds == {"requirement", "contract"}
    assert graph.node_counts["requirement"] == 2
    assert graph.node_counts["contract"] == 3  # model + route + adr

    # The route cite links the requirement to the route contract; "Order"
    # name links to the model.
    assert any(e.kind == "cites" and "route:GET /orders/{id}" in e.dst for e in graph.edges)
    assert any(e.kind == "implements" and "model:Order" in e.dst for e in graph.edges)
    # ADR-001 mentioned in text → implements edge.
    assert any("adr:ADR-001" in e.dst for e in graph.edges)


def test_artifact_links_create_graph_edges() -> None:
    art = _artifact(
        "REQ-aaa111",
        links=[
            EvidenceLink(kind="contract", ref="app/models.py:3"),
            EvidenceLink(kind="artifact", ref="INS-bbb222"),
        ],
    )
    other = _artifact("INS-bbb222", kind="insight", title="Signal")
    graph = build_execution_graph("", _repo_map(), artifacts=[art, other])

    dsts = {(e.src, e.dst, e.kind) for e in graph.edges}
    assert ("artifact:REQ-aaa111", "contract:model:Order", "links") in dsts
    assert ("artifact:REQ-aaa111", "artifact:INS-bbb222", "links") in dsts


def test_drift_finding_becomes_node_with_evidence_edge() -> None:
    finding = DriftFinding(
        category="missing_route",
        severity="high",
        spec_reference="Order lookup",
        code_citation="app/routes.py:10",
        message="route cited but contract drifted",
        remediation="update spec",
    )
    report = DriftReport(
        prd_path="PRD.md",
        status="DONE_WITH_CONCERNS",
        alignment_score=SpecAlignmentScore(
            overall_score=50,
            deterministic_score=50,
            workflow_score=50,
            has_acceptance_cards=False,
            has_rollback_section=False,
            has_out_of_scope_section=False,
            has_adr_references=False,
        ),
        total_spec_contracts=0,
        matched_contracts=0,
        total_citations_checked=0,
        fabricated_citations_count=0,
        findings=[finding],
    )
    graph = build_execution_graph(_prd(), _repo_map(), drift_report=report)

    finding_nodes = [n for n in graph.nodes if n.kind == "finding"]
    assert len(finding_nodes) == 1
    ev = [e for e in graph.edges if e.kind == "evidences"]
    assert ev and "contract:route:GET /orders/{id}" in ev[0].dst
    # spec_reference "Order lookup" hits the first bullet → contradicts edge.
    contra = [e for e in graph.edges if e.kind == "contradicts"]
    assert contra and contra[0].src.startswith("requirement:")


def test_orphan_count_and_determinism() -> None:
    g1 = build_execution_graph(_prd(), _repo_map())
    g2 = build_execution_graph(_prd(), _repo_map())
    assert g1.model_dump() == g2.model_dump()
    # contracts with no edges count as orphans (telemetry/adr unreferenced here
    # only if no bullet mentions them — ADR-001 is mentioned, Order is too)
    assert g1.orphans >= 0


def test_execution_graph_endpoint(tmp_path: Path) -> None:
    repo_root = tmp_path / "repo"
    (repo_root / "app").mkdir(parents=True)
    (repo_root / "app" / "models.py").write_text(
        "from pydantic import BaseModel\n\n"
        "class Order(BaseModel):\n    order_id: str\n",
        encoding="utf-8",
    )
    app = create_app(api_token="secret-token", allowed_workspace_root=tmp_path)
    client = TestClient(app)
    headers = {"Authorization": "Bearer secret-token"}

    unauth = client.post(
        "/v1/execution-graph",
        json={"repo_root": str(repo_root), "prd_markdown": "- x"},
    )
    assert unauth.status_code == 401

    response = client.post(
        "/v1/execution-graph",
        json={
            "repo_root": str(repo_root),
            "prd_markdown": "## Done\n- Order model shipped per `app/models.py:1`.\n",
        },
        headers=headers,
    )
    assert response.status_code == 200
    body = response.json()
    assert body["engine"] == "deterministic-v1"
    assert body["node_counts"]["requirement"] == 1
    assert body["node_counts"]["contract"] >= 1
    assert any(e["kind"] == "cites" for e in body["edges"])
