from __future__ import annotations

import hashlib
import hmac
import json
import tempfile
from pathlib import Path
from unittest.mock import patch

import attestline.workflows as workflows_mod
from attestline.agent_bench import (
    compute_ground_truth,
    get_bench_task,
    run_reference_agent,
    score_transcript,
)
from attestline.artifacts import FileArtifactStore
from attestline.benchmarks import benchmark_report, set_benchmark_opt_in
from attestline.comms import (
    comms_opt_in,
    parse_notion_event,
    parse_slack_event,
    set_comms_opt_in,
    verify_notion_signature,
    verify_slack_signature,
)
from attestline.drift import check_spec_drift
from attestline.execution_graph import build_execution_graph
from attestline.indexer import index_repository
from attestline.mcp_server import AttestlineMCPServer
from attestline.models import (
    EvalBenchmarkResult,
    EvalCaseResult,
    EvalSuiteResult,
    RepoMap,
    SemanticEvalResult,
)
from attestline.risk import predict_risk
from attestline.run_history import AuditRunRecord
from attestline.schedule import ScheduleItem, compute_schedule
from attestline.semantic_drift import audit_semantic_drift
from attestline.tenancy import OrgRegistry
from attestline.verification import verify_progress
from attestline.workflows import run_workflow

SAMPLE_MODELS_PY = """from pydantic import BaseModel, Field


class SubscriptionPlan(BaseModel):
    plan_id: str
    org_id: str
    monthly_price_cents: int
    seat_limit: int = Field(default=10)
    is_active: bool = True


class DriftWebhookPayload(BaseModel):
    repo_full_name: str
    pr_number: int
    commit_sha: str
"""

SAMPLE_ROUTES_PY = """from fastapi import APIRouter
from app.models import DriftWebhookPayload, SubscriptionPlan

router = APIRouter(prefix="/api/v1")


@router.get("/plans/{plan_id}", response_model=SubscriptionPlan)
async def get_plan(plan_id: str) -> SubscriptionPlan:
    return SubscriptionPlan(
        plan_id=plan_id,
        org_id="org_1",
        monthly_price_cents=2900,
    )


@router.post("/webhooks/github")
async def handle_github_webhook(payload: DriftWebhookPayload) -> dict[str, str]:
    return {"status": "queued"}
"""

SAMPLE_ADR_MD = """# ADR-001: Contract-first indexing
- **Status:** Accepted
- **Owner:** Justin Mafie

## Context
Index Pydantic and FastAPI contracts deterministically.
"""

SEEDED_PRD_MD = """# PRD: Billing and GitHub drift webhook

References `ADR-001` (`docs/adr/001-contract-first.md:1`).

## Current State
- Models defined in `app/models.py:4` and `app/models.py:12`.
- Routes implemented in `app/routes.py:8` and `app/routes.py:18`.
- Legacy billing helper in `app/nonexistent_service.py:44` and `app/models.py:999`.

## Contract Specifications
- `SubscriptionPlan.plan_id: str`
- `SubscriptionPlan.org_id: str`
- `SubscriptionPlan.monthly_price_cents: float`
- `SubscriptionPlan.billing_cycle: str`
- `AuditLogEntry.event_id: str`
- `GET /api/v1/plans/{plan_id}`
- `PUT /api/v1/webhooks/github`
- `DELETE /api/v1/plans/{plan_id}`

## Acceptance Criteria
1. Card: `protects=plan lookup and webhook ingestion; fails_when=schema drift or 422 payload error; no_claim=live Stripe webhook signature verification`

## Out of Scope
- Multi-currency tax calculation.

## Rollback Plan
- Revert webhook router registration and fall back to CLI drift check.
"""


SEMANTIC_EVAL_PRD_MD = """# PRD: Billing and webhook semantics

## Requirements
- The API must return each plan's plan_id and monthly_price_cents.
- Admins must not issue API keys to unknown orgs.
- Each plan costs at least 1000 cents per billing cycle.
- Incoming GitHub webhook deliveries are queued for processing.
- The webhook endpoint must reject payloads that fail schema validation.
"""


def _build_eval_fixture(root: Path) -> None:
    app_dir = root / "app"
    adr_dir = root / "docs" / "adr"
    app_dir.mkdir(parents=True)
    adr_dir.mkdir(parents=True)
    (app_dir / "models.py").write_text(SAMPLE_MODELS_PY, encoding="utf-8")
    (app_dir / "routes.py").write_text(SAMPLE_ROUTES_PY, encoding="utf-8")
    (adr_dir / "001-contract-first.md").write_text(SAMPLE_ADR_MD, encoding="utf-8")


class _ScriptedVerdictLLM:
    """Deterministic LLMClient stand-in for the semantic eval fixture.

    Every claim is judged ``implemented`` citing one real line and one
    fabricated path — the audit must verify the former and reject the
    latter, exercising the anti-hallucination gate on every verdict.
    """

    def __init__(self, real_path: str, real_line: int, fake_path: str) -> None:
        self._payload = json.dumps(
            {
                "verdict": "implemented",
                "confidence": 0.9,
                "rationale": "Fixture verdict for eval.",
                "citations": [
                    {"path": real_path, "line": real_line},
                    {"path": fake_path, "line": 44},
                ],
            }
        )

    def generate(self, *, system: str, prompt: str, max_tokens: int) -> str:
        return self._payload


def run_semantic_eval_benchmark() -> SemanticEvalResult:
    """Run the deterministic semantic-audit benchmark.

    Seeds five normative claims across all four claim kinds and a scripted
    verdict whose citations mix one real ``file:line`` with one fabricated
    path per claim. Passes only when every seeded claim is extracted and
    every fabricated citation is rejected.
    """
    with tempfile.TemporaryDirectory() as tmp_dir:
        root = Path(tmp_dir)
        _build_eval_fixture(root)
        repo_map = index_repository(root)
        report = audit_semantic_drift(
            SEMANTIC_EVAL_PRD_MD,
            repo_map,
            prd_path="eval_semantic_prd.md",
            repo_root=root,
            llm_client=_ScriptedVerdictLLM("app/models.py", 4, "app/ghost_service.py"),
        )

    seeded_claims = 5
    extracted_claims = len(report.claims)
    extracted_kinds = {verdict.claim.kind for verdict in report.claims}
    seeded_fabricated = extracted_claims
    rejected_fabricated = sum(
        1 for verdict in report.claims if "app/ghost_service.py:44" in verdict.unverified_citations
    )
    verified_real = sum(
        1
        for verdict in report.claims
        if any(e.path == "app/models.py" and e.line == 4 and e.verified for e in verdict.evidence)
    )
    unflagged_fabricated = max(0, seeded_fabricated - rejected_fabricated)

    passed = (
        extracted_claims == seeded_claims
        and extracted_kinds == {"obligation", "prohibition", "threshold", "behavior"}
        and unflagged_fabricated == 0
        and verified_real == extracted_claims
        and report.coverage_score == 100
    )

    return SemanticEvalResult(
        passed=passed,
        seeded_claims=seeded_claims,
        extracted_claims=extracted_claims,
        seeded_fabricated_citations=seeded_fabricated,
        rejected_fabricated_citations=rejected_fabricated,
        unflagged_fabricated_citations=unflagged_fabricated,
        coverage_score=report.coverage_score,
    )


def run_eval_benchmark() -> EvalBenchmarkResult:
    """Run deterministic spec-vs-code drift benchmark verifying >=85% recall and 0 unflagged fabricated citations."""
    with tempfile.TemporaryDirectory() as tmp_dir:
        root = Path(tmp_dir)
        _build_eval_fixture(root)
        repo_map = index_repository(root)
        report = check_spec_drift(
            SEEDED_PRD_MD,
            repo_map,
            prd_path="eval_seeded_prd.md",
            repo_root=root,
        )

    seeded_mismatches = 5
    mismatch_categories = {
        "type_mismatch",
        "missing_field",
        "missing_model",
        "method_mismatch",
        "missing_route",
    }
    detected_mismatches = sum(1 for f in report.findings if f.category in mismatch_categories)
    recall = min(1.0, detected_mismatches / seeded_mismatches)

    seeded_fabricated = 2
    detected_fabricated = report.fabricated_citations_count
    unflagged_fabricated = max(0, seeded_fabricated - detected_fabricated)

    semantic = run_semantic_eval_benchmark()
    passed = recall >= 0.85 and unflagged_fabricated == 0 and semantic.passed

    return EvalBenchmarkResult(
        passed=passed,
        seeded_mismatches=seeded_mismatches,
        detected_mismatches=detected_mismatches,
        recall=recall,
        seeded_fabricated_citations=seeded_fabricated,
        detected_fabricated_citations=detected_fabricated,
        unflagged_fabricated_citations=unflagged_fabricated,
        alignment_score=report.alignment_score.overall_score,
        semantic=semantic,
    )


# ---------------------------------------------------------------------------
# Deterministic eval suite — one seeded fixture per moat capability.
# ---------------------------------------------------------------------------


VERIFY_SUITE_PRD_MD = """# PRD: Progress claims fixture

## Shipped work
- REQ-001 the export endpoint is shipped in `app/routes.py`.
- REQ-002 the admin dashboard launched for all orgs.
- REQ-003 billing webhook is done via `app/ghost_service.py`.
"""

SCHEDULE_SUITE_PRD_MD = """# PRD: Scheduling fixture

## Work items
- REQ-001 scaffold the export pipeline.
- REQ-002 depends on REQ-001 build the invoice renderer.
- REQ-003 build the ledger export endpoint.
"""


class _EmptyRunHistory:
    """Run-history stub with no records (benchmark floor stays closed)."""

    def append(self, record: AuditRunRecord) -> AuditRunRecord:
        return record

    def query(self, **kwargs: object) -> list[AuditRunRecord]:
        return []


def _case_drift_recall() -> EvalCaseResult:
    with tempfile.TemporaryDirectory() as tmp_dir:
        root = Path(tmp_dir)
        _build_eval_fixture(root)
        repo_map = index_repository(root)
        report = check_spec_drift(SEEDED_PRD_MD, repo_map, prd_path="eval.md", repo_root=root)
    seeded = 5
    detected = sum(
        1
        for f in report.findings
        if f.category
        in {
            "type_mismatch",
            "missing_field",
            "missing_model",
            "method_mismatch",
            "missing_route",
        }
    )
    recall = detected / seeded
    passed = recall >= 0.85 and report.fabricated_citations_count >= 2
    return EvalCaseResult(
        name="drift_recall",
        passed=passed,
        detail=(
            f"recall {detected}/{seeded} = {recall:.0%}; "
            f"fabricated citations flagged: {report.fabricated_citations_count}"
        ),
        metrics={"recall": round(recall, 4), "findings": len(report.findings)},
    )


def _case_semantic_audit() -> EvalCaseResult:
    res = run_semantic_eval_benchmark()
    return EvalCaseResult(
        name="semantic_audit",
        passed=res.passed,
        detail=(
            f"claims {res.extracted_claims}/{res.seeded_claims}; "
            f"fabricated rejected {res.rejected_fabricated_citations}/"
            f"{res.seeded_fabricated_citations}; coverage {res.coverage_score}%"
        ),
        metrics={
            "extracted_claims": res.extracted_claims,
            "rejected_fabricated": res.rejected_fabricated_citations,
            "coverage": res.coverage_score,
        },
    )


def _case_progress_verification() -> EvalCaseResult:
    with tempfile.TemporaryDirectory() as tmp_dir:
        root = Path(tmp_dir)
        _build_eval_fixture(root)
        repo_map = index_repository(root)
        report = verify_progress(
            VERIFY_SUITE_PRD_MD,
            repo_map,
            repo_root=str(root),
            prd_path="verify.md",
        )
    verdicts = {c.claim_id: c.verdict for c in report.claims}
    # REQ-001 cites a real file → demonstrated; REQ-002 no citation →
    # claimed_only; REQ-003 cites a missing file → contradicted.
    passed = (
        report.claims_total == 3
        and verdicts.get("REQ-001") == "demonstrated"
        and verdicts.get("REQ-002") == "claimed_only"
        and verdicts.get("REQ-003") == "contradicted"
    )
    return EvalCaseResult(
        name="progress_verification",
        passed=passed,
        detail="; ".join(f"{k}={v}" for k, v in sorted(verdicts.items())),
        metrics={
            "claims": report.claims_total,
            "demonstrated": report.demonstrated,
            "claimed_only": report.claimed_only,
            "contradicted": report.contradicted,
        },
    )


def _case_execution_graph() -> EvalCaseResult:
    with tempfile.TemporaryDirectory() as tmp_dir:
        root = Path(tmp_dir)
        _build_eval_fixture(root)
        repo_map = index_repository(root)
        drift = check_spec_drift(SEEDED_PRD_MD, repo_map, prd_path="eval.md", repo_root=root)
        graph = build_execution_graph(
            SEEDED_PRD_MD,
            repo_map,
            drift_report=drift,
            repo_root=str(root),
            prd_path="eval.md",
        )
    kinds = {n.kind for n in graph.nodes}
    passed = (
        "requirement" in kinds
        and "contract" in kinds
        and len(graph.edges) > 0
        and sum(graph.node_counts.values()) == len(graph.nodes)
    )
    return EvalCaseResult(
        name="execution_graph",
        passed=passed,
        detail=(f"{len(graph.nodes)} nodes, {len(graph.edges)} edges, kinds={sorted(kinds)}"),
        metrics={
            "nodes": len(graph.nodes),
            "edges": len(graph.edges),
            "orphans": graph.orphans,
        },
    )


def _case_risk_prediction() -> EvalCaseResult:
    with tempfile.TemporaryDirectory() as tmp_dir:
        root = Path(tmp_dir)
        _build_eval_fixture(root)
        repo_map = index_repository(root)
        report = check_spec_drift(SEEDED_PRD_MD, repo_map, prd_path="eval.md", repo_root=root)
        pred = predict_risk(
            report,
            repo_root=str(root),
            prd_path="eval.md",
            history=[],
        )
    passed = (
        0 <= pred.score <= 100
        and pred.level in {"low", "medium", "high", "critical"}
        and 0.0 <= pred.probability <= 1.0
        and pred.calibration is not None
    )
    return EvalCaseResult(
        name="risk_prediction",
        passed=passed,
        detail=f"score={pred.score} level={pred.level} trend={pred.trend}",
        metrics={"score": pred.score, "factors": len(pred.factors)},
    )


def _case_schedule_cpm() -> EvalCaseResult:
    plan = compute_schedule(SCHEDULE_SUITE_PRD_MD)
    by_id = {i.req_id: i for i in plan.items}
    # REQ-002 depends on REQ-001 → REQ-002 cannot start before REQ-001 ends.
    dep_ok = (
        "REQ-001" in by_id.get("REQ-002", _dummy_item()).depends_on
        and by_id["REQ-002"].earliest_start >= by_id["REQ-001"].earliest_finish
    )
    passed = (
        plan.item_count == 3
        and plan.edge_count >= 1
        and dep_ok
        and "REQ-002" in plan.critical_path
        and not plan.cycles
    )
    return EvalCaseResult(
        name="schedule_cpm",
        passed=passed,
        detail=(
            f"duration={plan.project_duration} "
            f"critical={plan.critical_path} cycles={len(plan.cycles)}"
        ),
        metrics={
            "items": plan.item_count,
            "edges": plan.edge_count,
            "critical_path_len": len(plan.critical_path),
        },
    )


def _dummy_item() -> ScheduleItem:
    return ScheduleItem(req_id="", section="", text="")


def _case_comms_ingestion() -> EvalCaseResult:
    slack_body = b'{"type":"event_callback","event_id":"E1","event":{"type":"message","text":"hi","channel":"C1"}}'
    ts = "1700000000"
    sig = "v0=" + hmac.new(b"sec", f"v0:{ts}:".encode() + slack_body, hashlib.sha256).hexdigest()
    slack_ok = verify_slack_signature(slack_body, ts, sig, "sec", now=1700000100.0)
    slack_replay = verify_slack_signature(slack_body, ts, sig, "sec", now=1700000900.0)
    notion_body = b'{"type":"page.content_updated","id":"n1"}'
    notion_sig = hmac.new(b"nsec", notion_body, hashlib.sha256).hexdigest()
    notion_ok = verify_notion_signature(notion_body, notion_sig, "nsec")
    parsed = (
        parse_slack_event(json.loads(slack_body)) is not None
        and parse_notion_event(json.loads(notion_body)) is not None
    )
    with tempfile.TemporaryDirectory() as tmp_dir:
        store = FileArtifactStore(Path(tmp_dir) / "a.json")
        set_comms_opt_in(store, "acme", opted_in=True)
        consent_ok = comms_opt_in(store, "acme")
    passed = slack_ok and not slack_replay and notion_ok and parsed and consent_ok
    return EvalCaseResult(
        name="comms_ingestion",
        passed=passed,
        detail=(
            f"slack_sig={slack_ok} replay_rejected={not slack_replay} "
            f"notion_sig={notion_ok} parsed={parsed} consent={consent_ok}"
        ),
        metrics={
            "slack_sig": int(slack_ok),
            "replay_rejected": int(not slack_replay),
            "notion_sig": int(notion_ok),
        },
    )


def _case_benchmark_privacy() -> EvalCaseResult:
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp = Path(tmp_dir)
        reg = OrgRegistry(tmp / "orgs.db")
        for oid in ("a", "b"):
            reg.create_org(oid, org_id=oid)
        store = FileArtifactStore(tmp / "a.json")
        for oid in ("a", "b"):
            set_benchmark_opt_in(store, oid, opted_in=True)
        report = benchmark_report(
            reg,
            store,
            _EmptyRunHistory(),
            min_cohort=3,
        )
    passed = (
        not report.released
        and report.metrics == {}
        and report.opted_in_orgs == 2
        and report.contributing_orgs == 0
    )
    return EvalCaseResult(
        name="benchmark_privacy",
        passed=passed,
        detail=report.reason[:120],
        metrics={"opted_in": report.opted_in_orgs, "released": int(report.released)},
    )


def _workflow_fixture() -> tuple[tempfile.TemporaryDirectory[str], RepoMap]:
    """Build the seeded fixture and return (tmpdir handle, repo_map)."""
    tmp = tempfile.TemporaryDirectory()
    root = Path(tmp.name)
    _build_eval_fixture(root)
    return tmp, index_repository(root)


def _case_workflow_release_check() -> EvalCaseResult:
    tmp, repo_map = _workflow_fixture()
    try:
        result = run_workflow(
            "release-check",
            repo_map=repo_map,
            prd_markdown=SEEDED_PRD_MD,
            prd_path="eval.md",
            repo_root=Path(tmp.name),
            llm_client=None,
        )
    finally:
        tmp.cleanup()
    step_ids = [s.id for s in result.steps]
    all_done = all(s.status == "done" for s in result.steps)
    # SEEDED_PRD_MD has fabricated citations → deterministic verdict is "hold".
    passed = (
        step_ids == ["drift-audit", "edge-cases", "scope-coverage", "pm-summary"]
        and all_done
        and result.ship_recommendation == "hold"
        and result.verdict == "hold"
        and result.artifacts.get("findings_count", 0) > 0
        and "checklist_items" in result.artifacts
        and "scope_coverage_percent" in result.artifacts
        and bool(result.top_risks)
    )
    return EvalCaseResult(
        name="workflow_release_check",
        passed=passed,
        detail=(
            f"steps={step_ids} verdict={result.ship_recommendation} "
            f"findings={result.artifacts.get('findings_count')}"
        ),
        metrics={
            "steps": len(result.steps),
            "findings": int(result.artifacts.get("findings_count", 0)),
        },
    )


def _case_workflow_spec_review() -> EvalCaseResult:
    tmp, repo_map = _workflow_fixture()
    try:
        result = run_workflow(
            "spec-review",
            repo_map=repo_map,
            prd_markdown=SEEDED_PRD_MD,
            prd_path="eval.md",
            repo_root=Path(tmp.name),
            llm_client=None,
        )
    finally:
        tmp.cleanup()
    step_ids = [s.id for s in result.steps]
    passed = (
        step_ids == ["drift-audit", "fix-prd", "pm-summary"]
        and all(s.status == "done" for s in result.steps)
        and result.ship_recommendation == "hold"
        and isinstance(result.artifacts.get("repairable"), int)
    )
    return EvalCaseResult(
        name="workflow_spec_review",
        passed=passed,
        detail=(
            f"steps={step_ids} verdict={result.ship_recommendation} "
            f"repairable={result.artifacts.get('repairable')}"
        ),
        metrics={"steps": len(result.steps)},
    )


def _case_workflow_determinism() -> EvalCaseResult:
    tmp, repo_map = _workflow_fixture()
    try:
        first = run_workflow(
            "release-check",
            repo_map=repo_map,
            prd_markdown=SEEDED_PRD_MD,
            prd_path="eval.md",
            repo_root=Path(tmp.name),
            llm_client=None,
        )
        second = run_workflow(
            "release-check",
            repo_map=repo_map,
            prd_markdown=SEEDED_PRD_MD,
            prd_path="eval.md",
            repo_root=Path(tmp.name),
            llm_client=None,
        )
    finally:
        tmp.cleanup()
    passed = first.model_dump() == second.model_dump()
    return EvalCaseResult(
        name="workflow_determinism",
        passed=passed,
        detail="two identical runs produce identical results",
        metrics={"steps": len(first.steps)},
    )


def _case_workflow_failure_isolation() -> EvalCaseResult:
    tmp, repo_map = _workflow_fixture()
    try:
        with patch.object(
            workflows_mod,
            "generate_edge_case_checklist",
            side_effect=RuntimeError("simulated step failure"),
        ):
            result = run_workflow(
                "release-check",
                repo_map=repo_map,
                prd_markdown=SEEDED_PRD_MD,
                prd_path="eval.md",
                repo_root=Path(tmp.name),
                llm_client=None,
            )
    finally:
        tmp.cleanup()
    by_id = {s.id: s for s in result.steps}
    failed_step = by_id.get("edge-cases")
    passed = (
        failed_step is not None
        and failed_step.status == "failed"
        and by_id.get("drift-audit") is not None
        and by_id["drift-audit"].status == "done"
        and by_id.get("pm-summary") is not None
        and by_id["pm-summary"].status == "done"
        and result.ship_recommendation == "hold"
    )
    return EvalCaseResult(
        name="workflow_failure_isolation",
        passed=passed,
        detail=(
            f"edge-cases={failed_step.status if failed_step else 'missing'} "
            f"verdict={result.ship_recommendation}"
        ),
        metrics={"steps": len(result.steps)},
    )


def _case_agent_bench() -> EvalCaseResult:
    task = get_bench_task("spec-drift-audit")
    if task is None:
        return EvalCaseResult(name="agent_bench", passed=False, detail="benchmark task missing")
    tmp, repo_map = _workflow_fixture()
    try:
        transcript = run_reference_agent(
            "spec-drift-audit",
            repo_root=Path(tmp.name),
            prd_markdown=SEEDED_PRD_MD,
            prd_path="eval.md",
            server=AttestlineMCPServer(),
        )
        truth = compute_ground_truth(
            "spec-drift-audit",
            repo_map=repo_map,
            repo_root=Path(tmp.name),
            prd_markdown=SEEDED_PRD_MD,
            prd_path="eval.md",
            ticket_id="",
            ticket_title="",
            ticket_description="",
            provider="linear",
        )
        score = score_transcript(task, transcript, truth)
    finally:
        tmp.cleanup()
    passed = score.score == 100 and transcript.final_answer != ""
    return EvalCaseResult(
        name="agent_bench",
        passed=passed,
        detail=(
            f"reference agent score={score.score} "
            f"calls={len(transcript.calls)} verdict_match={score.verdict_match}"
        ),
        metrics={"score": score.score, "calls": len(transcript.calls)},
    )


def run_eval_suite() -> EvalSuiteResult:
    """Run every deterministic eval case and aggregate pass/fail."""
    cases = [
        _case_drift_recall(),
        _case_semantic_audit(),
        _case_progress_verification(),
        _case_execution_graph(),
        _case_risk_prediction(),
        _case_schedule_cpm(),
        _case_comms_ingestion(),
        _case_benchmark_privacy(),
        _case_workflow_release_check(),
        _case_workflow_spec_review(),
        _case_workflow_determinism(),
        _case_workflow_failure_isolation(),
        _case_agent_bench(),
    ]
    passed_count = sum(1 for c in cases if c.passed)
    return EvalSuiteResult(
        passed=passed_count == len(cases),
        cases_passed=passed_count,
        cases_total=len(cases),
        cases=cases,
    )
