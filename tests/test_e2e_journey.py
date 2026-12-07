"""End-to-end journey test — the release-gate criterion (ADR-index M52).

Drives the full evidence-native chain in one deterministic pass:

    feedback ingest → source artifacts
      → insight → opportunity → requirement (verified artifact links)
      → verified contract + telemetry evidence links
      → RICE score → link freshness → release readiness
      → Keelway handoff (gated task + tape trace) → decision log
      → AI PRD draft citing the whole graph

Every hop uses the same store parametrization (file + sqlite) as the
unit suites; the repo index is a real ``RepoMap`` over a tmp repo root.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from attestline.artifacts import (
    ArtifactStore,
    EvidenceLink,
    FileArtifactStore,
    SQLiteArtifactStore,
    check_link_freshness,
    verify_evidence_link,
)
from attestline.decisions import decision_log, supersede_decision
from attestline.experiments import compute_experiment
from attestline.handoff import handoff_requirement
from attestline.ingest import parse_feedback
from attestline.models import RepoMap, TelemetryContract
from attestline.prd import draft_prd
from attestline.readiness import compute_readiness
from attestline.scoring import score_artifact

ORG = "acme"


class _FakeGateway:
    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    def call_tool(self, name: str, arguments: dict[str, Any], trace_id: str) -> dict[str, Any]:
        self.calls.append({"name": name, "arguments": arguments, "trace_id": trace_id})
        return {
            "jsonrpc": "2.0",
            "id": "e2e",
            "result": {"content": [{"type": "text", "text": "TASK-1"}]},
        }


def _file_store(tmp_path: Path) -> FileArtifactStore:
    return FileArtifactStore(tmp_path / "artifacts.json")


def _sqlite_store(tmp_path: Path) -> SQLiteArtifactStore:
    return SQLiteArtifactStore(tmp_path / "artifacts.db")


@pytest.fixture(params=[_file_store, _sqlite_store], ids=["file", "sqlite"])
def store(request: Any, tmp_path: Path) -> ArtifactStore:
    built: ArtifactStore = request.param(tmp_path)
    return built


@pytest.fixture
def repo(tmp_path: Path) -> tuple[RepoMap, Path]:
    root = tmp_path / "repo"
    (root / "src").mkdir(parents=True)
    (root / "src" / "billing.py").write_text(
        "def charge():\n    track_event('invoice_paid')\n    return True\n",
        encoding="utf-8",
    )
    rmap = RepoMap(
        repo_root=str(root),
        indexed_files=["src/billing.py"],
        telemetry=[
            TelemetryContract(
                event_name="invoice_paid",
                source_kind="track_event",
                file_path="src/billing.py",
                line=2,
            )
        ],
    )
    return rmap, root


def _verified_link(
    store: ArtifactStore,
    org: str,
    art_id: str,
    kind: str,
    ref: str,
    *,
    repo_map: RepoMap | None = None,
    repo_root: Path | None = None,
) -> None:
    link = EvidenceLink(kind=kind, ref=ref)  # type: ignore[arg-type]
    stamp = verify_evidence_link(store, org, link, repo_map=repo_map, repo_root=repo_root)
    store.add_link(
        org,
        art_id,
        EvidenceLink(kind=kind, ref=ref, verified_at=stamp),  # type: ignore[arg-type]
    )


def test_full_evidence_journey(store: ArtifactStore, repo: tuple[RepoMap, Path]) -> None:
    rmap, root = repo

    # ── 1. Feedback ingest → source artifacts ──────────────────────────
    items = parse_feedback(
        "# Support tickets\n\n"
        "- [billing] Invoices fail for annual plans\n"
        "- [billing] Tax ID missing on receipts\n",
        "markdown",
    )
    assert len(items) == 2
    sources = [
        store.create_artifact(
            ORG,
            "source",
            item["title"],
            body=item["body"],
            product="web",
            attrs={**item["attrs"], "ingest_format": "markdown"},
            created_by="ingest",
        )
        for item in items
    ]
    assert all(s.kind == "source" for s in sources)

    # ── 2. insight → opportunity → requirement (verified artifact links)
    insight = store.create_artifact(
        ORG,
        "insight",
        "Annual-plan invoicing is broken",
        body="Two independent tickets cite the same failure",
        product="web",
        created_by="t",
    )
    for src in sources:
        _verified_link(store, ORG, insight.artifact_id, "artifact", src.artifact_id)

    opp = store.create_artifact(
        ORG,
        "opportunity",
        "Fix annual-plan billing",
        body="Recover revenue + trust",
        product="web",
        created_by="t",
    )
    _verified_link(store, ORG, opp.artifact_id, "artifact", insight.artifact_id)

    req = store.create_artifact(
        ORG,
        "requirement",
        "REQ-annual-billing",
        body="Annual plans must invoice correctly and include tax IDs",
        product="web",
        attrs={"reach": 1200, "impact": 2, "confidence": 85, "effort": 2},
        created_by="t",
    )
    _verified_link(store, ORG, req.artifact_id, "artifact", opp.artifact_id)
    _verified_link(store, ORG, req.artifact_id, "artifact", insight.artifact_id)

    # ── 3. Verified code + telemetry evidence ──────────────────────────
    _verified_link(
        store,
        ORG,
        req.artifact_id,
        "contract",
        "src/billing.py:1",
        repo_map=rmap,
        repo_root=root,
    )
    _verified_link(
        store,
        ORG,
        req.artifact_id,
        "telemetry",
        "invoice_paid",
        repo_map=rmap,
        repo_root=root,
    )

    req_now = store.get_artifact(ORG, req.artifact_id)
    assert req_now is not None
    verified = [l for l in req_now.links if l.verified_at]
    assert len(verified) == 4  # opp + insight + contract + telemetry

    # ── 4. Score + freshness ───────────────────────────────────────────
    score = score_artifact(
        req.artifact_id,
        req_now.attrs,
        link_count=len(req_now.links),
        verified_links=len(verified),
    )
    assert score.score == pytest.approx(1020.0)  # 1200*2*0.85/2

    verdicts = [
        check_link_freshness(store, ORG, link, repo_map=rmap, repo_root=root)
        for link in req_now.links
    ]
    assert all(v.status == "verified" for v in verdicts)

    # ── 5. Experiment binding (flag absent → honest unbound) ───────────
    exp = store.create_artifact(
        ORG,
        "experiment",
        "EXP-invoice-metric",
        body="Measure invoice_paid lift",
        product="web",
        attrs={"flag_key": "annual_billing_v2", "metrics": ["invoice_paid"]},
        created_by="t",
    )
    exp_report = compute_experiment(exp, repo_map=rmap, repo_root=root)
    # flag_key has no call site in the fixture repo → unbound (gate fails)
    assert exp_report.status == "unbound"
    assert exp_report.metrics_indexed == ["invoice_paid"]

    # ── 6. Release readiness over the requirement ──────────────────────
    rel = store.create_artifact(
        ORG,
        "release",
        "v2.4 — billing fixes",
        body="Ship annual-plan billing",
        product="web",
        created_by="t",
    )
    _verified_link(store, ORG, rel.artifact_id, "artifact", req.artifact_id)
    rel_now = store.get_artifact(ORG, rel.artifact_id)
    assert rel_now is not None
    readiness = compute_readiness(store, ORG, rel_now, repo_map=rmap, repo_root=root)
    assert readiness.verdict == "ready"
    assert readiness.counts == {"ready": 1}

    # ── 7. Keelway handoff — gated task + tape trace ───────────────────
    gw = _FakeGateway()
    receipt = handoff_requirement(
        store,
        ORG,
        req.artifact_id,
        gateway=gw,
        tool="tasks__create_task",
    )
    assert receipt.status == "dispatched"
    assert receipt.trace_id
    req_handed = store.get_artifact(ORG, req.artifact_id)
    assert req_handed is not None
    assert req_handed.attrs["handoff"]["status"] == "dispatched"
    # the handoff carried the evidence chain to the gateway
    sent_task = gw.calls[0]["arguments"]["task"]
    assert sent_task["artifact_id"] == req.artifact_id
    assert len(sent_task["evidence"]) >= 4

    # ── 8. Decision log — the call that shipped it ─────────────────────
    dec_old = store.create_artifact(
        ORG,
        "decision",
        "Ship billing fix in v2.4",
        product="web",
        attrs={"status": "accepted"},
        created_by="t",
    )
    dec_new = store.create_artifact(
        ORG,
        "decision",
        "Ship billing fix in v2.4 hotfix",
        product="web",
        attrs={"status": "proposed"},
        created_by="t",
    )
    supersede_decision(store, ORG, dec_old.artifact_id, dec_new.artifact_id)
    log = decision_log(store, ORG)
    assert log.counts == {"superseded": 1, "accepted": 1}
    assert [e.artifact_id for e in log.current] == [dec_new.artifact_id]

    # ── 9. PRD draft cites the graph ───────────────────────────────────
    draft = draft_prd(store, ORG, product="web")
    assert draft.method == "deterministic"
    assert "REQ-annual-billing" in draft.markdown
    assert "invoice_paid" in draft.markdown or "billing" in draft.markdown
    # evidence labels appear — verified links marked as such
    assert "verified" in draft.markdown


def test_journey_rejects_unverified_handoff_target(
    store: ArtifactStore,
) -> None:
    """A non-requirement artifact cannot enter the handoff hop."""
    src = store.create_artifact(ORG, "source", "raw feedback", created_by="t")
    with pytest.raises(Exception, match="not requirement"):
        handoff_requirement(
            store,
            ORG,
            src.artifact_id,
            gateway=_FakeGateway(),
            tool="tasks__create_task",
        )
