"""Verification layer: reported vs demonstrable progress (moat phase 1)."""

from pathlib import Path

from fastapi.testclient import TestClient

from api.server import create_app
from pmcursor.artifacts import Artifact, EvidenceLink
from pmcursor.models import RepoMap
from pmcursor.verification import verify_progress


def _repo_map() -> RepoMap:
    return RepoMap(
        repo_root="/repo",
        models=[],
        routes=[],
        telemetry=[],
        adrs=[],
        indexed_files=["app/models.py", "app/routes.py", "docs/PRD.md"],
    )


def _artifact(
    artifact_id: str,
    *,
    kind: str = "requirement",
    title: str = "Thing",
    body: str = "",
    attrs: dict[str, object] | None = None,
    links: list[EvidenceLink] | None = None,
) -> Artifact:
    return Artifact(
        artifact_id=artifact_id,
        org_id="org1",
        kind=kind,  # type: ignore[arg-type]
        title=title,
        body=body,
        attrs=attrs or {},
        links=links or [],
        created_at="2025-01-01T00:00:00Z",
        updated_at="2025-01-01T00:00:00Z",
    )


def _link(kind: str, ref: str) -> EvidenceLink:
    return EvidenceLink(kind=kind, ref=ref)  # type: ignore[arg-type]


def test_done_claim_with_resolving_citation_is_demonstrated() -> None:
    prd = (
        "## Shipped\n"
        "- Order schema is implemented in `app/models.py:3`.\n"
        "- Refunds are out of scope.\n"
    )
    report = verify_progress(prd, _repo_map())

    assert report.claims_total == 1
    claim = report.claims[0]
    assert claim.verdict == "demonstrated"
    assert claim.citations[0].state == "verified"
    assert report.demonstrated == 1
    # The non-claim bullet was scanned but produced no claim.
    assert report.spec_bullets_scanned == 2


def test_done_claim_with_fabricated_citation_is_contradicted() -> None:
    prd = "## Status\n- Payments shipped last sprint per `app/payments.py:42`.\n"
    report = verify_progress(prd, _repo_map())

    assert report.claims_total == 1
    claim = report.claims[0]
    assert claim.verdict == "contradicted"
    assert claim.fabricated_citations == 1
    assert claim.citations[0].state == "unverified"


def test_done_claim_without_citations_is_claimed_only() -> None:
    prd = "## Status\n- The migration is complete and verified.\n"
    report = verify_progress(prd, _repo_map())

    assert report.claims[0].verdict == "claimed_only"
    assert report.claimed_only == 1


def test_non_completion_bullets_are_not_claims() -> None:
    prd = (
        "## Requirements\n"
        "- The system SHALL validate orders on `app/models.py:3`.\n"
        "- MUST reject negative totals.\n"
    )
    report = verify_progress(prd, _repo_map())

    assert report.claims_total == 0
    assert report.spec_bullets_scanned == 2


def test_artifact_status_drives_claim_with_verified_link() -> None:
    art = _artifact(
        "REQ-abc123",
        attrs={"status": "done"},
        links=[_link("contract", "app/models.py:3")],
    )
    report = verify_progress("", _repo_map(), artifacts=[art])

    assert report.claims_total == 1
    claim = report.claims[0]
    assert claim.source == "artifact"
    assert claim.claim_id == "REQ-abc123"
    assert claim.verdict == "demonstrated"


def test_artifact_done_status_with_dead_link_is_contradicted() -> None:
    art = _artifact(
        "RMP-def456",
        kind="roadmap_item",
        attrs={"status": "shipped"},
        links=[_link("contract", "app/missing.py:9")],
    )
    report = verify_progress("", _repo_map(), artifacts=[art])

    assert report.claims[0].verdict == "contradicted"


def test_artifact_without_done_marker_is_ignored() -> None:
    art = _artifact("REQ-zzz999", title="Investigate caching", body="TBD")
    report = verify_progress("", _repo_map(), artifacts=[art])

    assert report.claims_total == 0


def test_route_citation_resolves_against_route_contract() -> None:
    from pmcursor.models import RouteContract

    repo_map = RepoMap(
        repo_root="/repo",
        routes=[
            RouteContract(
                method="GET",
                path="/orders/{id}",
                function_name="get_order",
                file_path="app/routes.py",
                line=10,
            )
        ],
        indexed_files=["app/routes.py"],
    )
    prd = "## API\n- Order lookup shipped: `GET /orders/{id}`.\n"
    report = verify_progress(prd, repo_map)

    assert report.claims[0].verdict == "demonstrated"


def test_progress_endpoint_requires_auth_and_returns_report(tmp_path: Path) -> None:
    repo_root = tmp_path / "repo"
    (repo_root / "app").mkdir(parents=True)
    (repo_root / "app" / "models.py").write_text(
        "class Order:\n    pass\n", encoding="utf-8"
    )
    app = create_app(
        api_token="secret-token", allowed_workspace_root=tmp_path
    )
    client = TestClient(app)
    headers = {"Authorization": "Bearer secret-token"}

    unauth = client.post(
        "/v1/verify/progress",
        json={"repo_root": str(repo_root), "prd_markdown": "- x done"},
    )
    assert unauth.status_code == 401

    response = client.post(
        "/v1/verify/progress",
        json={
            "repo_root": str(repo_root),
            "prd_markdown": "## Done\n- Order model shipped per `app/models.py:1`.\n",
        },
        headers=headers,
    )
    assert response.status_code == 200
    body = response.json()
    assert body["engine"] == "deterministic-v1"
    assert body["claims_total"] == 1
    assert body["demonstrated"] == 1
