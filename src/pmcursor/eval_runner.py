from __future__ import annotations

import json
import tempfile
from pathlib import Path

from pmcursor.drift import check_spec_drift
from pmcursor.indexer import index_repository
from pmcursor.models import EvalBenchmarkResult, SemanticEvalResult
from pmcursor.semantic_drift import audit_semantic_drift

SAMPLE_MODELS_PY = '''from pydantic import BaseModel, Field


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
'''

SAMPLE_ROUTES_PY = '''from fastapi import APIRouter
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
'''

SAMPLE_ADR_MD = '''# ADR-001: Contract-first indexing
- **Status:** Accepted
- **Owner:** Justin Mafie

## Context
Index Pydantic and FastAPI contracts deterministically.
'''

SEEDED_PRD_MD = '''# PRD: Billing and GitHub drift webhook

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
'''


SEMANTIC_EVAL_PRD_MD = '''# PRD: Billing and webhook semantics

## Requirements
- The API must return each plan's plan_id and monthly_price_cents.
- Admins must not issue API keys to unknown orgs.
- Each plan costs at least 1000 cents per billing cycle.
- Incoming GitHub webhook deliveries are queued for processing.
- The webhook endpoint must reject payloads that fail schema validation.
'''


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
            llm_client=_ScriptedVerdictLLM(
                "app/models.py", 4, "app/ghost_service.py"
            ),
        )

    seeded_claims = 5
    extracted_claims = len(report.claims)
    extracted_kinds = {verdict.claim.kind for verdict in report.claims}
    seeded_fabricated = extracted_claims
    rejected_fabricated = sum(
        1
        for verdict in report.claims
        if "app/ghost_service.py:44" in verdict.unverified_citations
    )
    verified_real = sum(
        1
        for verdict in report.claims
        if any(
            e.path == "app/models.py" and e.line == 4 and e.verified
            for e in verdict.evidence
        )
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
    detected_mismatches = sum(
        1 for f in report.findings if f.category in mismatch_categories
    )
    recall = min(1.0, detected_mismatches / seeded_mismatches)

    seeded_fabricated = 2
    detected_fabricated = report.fabricated_citations_count
    unflagged_fabricated = max(0, seeded_fabricated - detected_fabricated)

    semantic = run_semantic_eval_benchmark()
    passed = (
        recall >= 0.85 and unflagged_fabricated == 0 and semantic.passed
    )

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
