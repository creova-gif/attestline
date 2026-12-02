"""Agentic PM workflows — multi-step pipelines over an indexed RepoMap.

Each workflow runs an ordered list of deterministic steps (drift audit,
checklist generation, scope coverage, citation repair suggestions, PM
summary) and returns every step's outcome so callers can render agent
progress. LLM narration is used only for the final summary step and only
when a working client is supplied; every gate stays deterministic.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from pmcursor.checklists import generate_edge_case_checklist
from pmcursor.drift import check_spec_drift, fix_prd_markdown
from pmcursor.llm import LLMClient, summarize_drift_report
from pmcursor.models import FixPrdResult, RepoMap
from pmcursor.release_notes import compute_scope_coverage

WorkflowName = Literal["release-check", "spec-review"]

WORKFLOW_NAMES: tuple[WorkflowName, ...] = ("release-check", "spec-review")


class AgentStep(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    label: str
    status: Literal["done", "failed", "skipped"]
    summary: str
    detail: str | None = None


class AgentRunResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    workflow: WorkflowName
    steps: list[AgentStep]
    verdict: str | None = None
    headline: str | None = None
    narrative_markdown: str | None = None
    ship_recommendation: str | None = None
    top_risks: list[str] = Field(default_factory=list)
    suggested_spec_edits: list[str] = Field(default_factory=list)
    artifacts: dict[str, Any] = Field(default_factory=dict)


def _step(
    step_id: str,
    label: str,
    fn: Any,
) -> tuple[AgentStep, Any]:
    """Run one workflow step, capturing success/failure without aborting."""
    try:
        value = fn()
    except Exception as exc:  # noqa: BLE001 — a failed step must not kill the run
        return (
            AgentStep(
                id=step_id,
                label=label,
                status="failed",
                summary=f"failed: {exc}",
            ),
            None,
        )
    return (
        AgentStep(
            id=step_id,
            label=label,
            status="done",
            summary=_step_summary(step_id, value),
        ),
        value,
    )


def _step_summary(step_id: str, value: Any) -> str:
    if step_id == "drift-audit":
        return (
            f"{len(value.findings)} findings · "
            f"score {value.alignment_score.overall_score}/100 · {value.status}"
        )
    if step_id == "edge-cases":
        return f"{value.total_items} items · {value.p0_count} P0"
    if step_id == "scope-coverage":
        return (
            f"{value.covered_contracts}/{value.total_repo_contracts} contracts "
            f"({value.coverage_percent:.0f}%)"
        )
    if step_id == "fix-prd":
        return (
            f"{value.fixed_citations_count} citations + "
            f"{value.fixed_types_count} types repairable"
        )
    if step_id == "pm-summary":
        return f"{value.ship_recommendation} — {value.headline}"
    return "done"


def _collect_summary(
    result: AgentRunResult,
    summary: Any,
) -> AgentRunResult:
    return result.model_copy(
        update={
            "verdict": summary.ship_recommendation,
            "headline": summary.headline,
            "narrative_markdown": summary.narrative_markdown,
            "ship_recommendation": summary.ship_recommendation,
            "top_risks": list(summary.top_risks),
            "suggested_spec_edits": list(summary.suggested_spec_edits),
        }
    )


def run_release_check(
    *,
    repo_map: RepoMap,
    prd_markdown: str,
    prd_path: str,
    repo_root: Path | None,
    llm_client: LLMClient | None,
) -> AgentRunResult:
    """Pre-ship gate: audit → edge cases → scope coverage → PM verdict."""
    steps: list[AgentStep] = []
    artifacts: dict[str, Any] = {}

    audit_step, report = _step(
        "drift-audit",
        "Run drift audit",
        lambda: check_spec_drift(
            prd_markdown,
            repo_map,
            prd_path=prd_path,
            repo_root=repo_root,
        ),
    )
    steps.append(audit_step)
    if report is not None:
        artifacts["drift_status"] = report.status
        artifacts["alignment_score"] = report.alignment_score.overall_score
        artifacts["findings_count"] = len(report.findings)

    checklist_step, checklist = _step(
        "edge-cases",
        "Generate edge-case checklist",
        lambda: generate_edge_case_checklist(
            repo_map,
            prd_markdown=prd_markdown,
            repo_root=repo_root,
        ),
    )
    steps.append(checklist_step)
    if checklist is not None:
        artifacts["checklist_items"] = checklist.total_items
        artifacts["checklist_p0"] = checklist.p0_count

    coverage_step, coverage = _step(
        "scope-coverage",
        "Compute scope coverage",
        lambda: compute_scope_coverage(prd_markdown, repo_map),
    )
    steps.append(coverage_step)
    if coverage is not None:
        artifacts["scope_coverage_percent"] = coverage.coverage_percent

    summary = None
    if report is None:
        steps.append(
            AgentStep(
                id="pm-summary",
                label="Write PM verdict",
                status="skipped",
                summary="skipped: drift audit failed",
            )
        )
    else:
        pm_step, summary = _step(
            "pm-summary",
            "Write PM verdict",
            lambda: summarize_drift_report(report, llm_client=llm_client),
        )
        steps.append(pm_step)

    result = AgentRunResult(
        workflow="release-check",
        steps=steps,
        artifacts=artifacts,
    )
    if summary is not None:
        result = _collect_summary(result, summary)
    return result


def run_spec_review(
    *,
    repo_map: RepoMap,
    prd_markdown: str,
    prd_path: str,
    repo_root: Path | None,
    llm_client: LLMClient | None,
) -> AgentRunResult:
    """Spec health: audit → repair suggestions → PM verdict."""
    steps: list[AgentStep] = []
    artifacts: dict[str, Any] = {}

    audit_step, report = _step(
        "drift-audit",
        "Run drift audit",
        lambda: check_spec_drift(
            prd_markdown,
            repo_map,
            prd_path=prd_path,
            repo_root=repo_root,
        ),
    )
    steps.append(audit_step)
    if report is not None:
        artifacts["drift_status"] = report.status
        artifacts["alignment_score"] = report.alignment_score.overall_score
        artifacts["findings_count"] = len(report.findings)

    fix_step, fix_result = _step(
        "fix-prd",
        "Find repairable citations and types",
        lambda: fix_prd_markdown(
            prd_markdown,
            repo_map,
            prd_path=prd_path,
            repo_root=repo_root,
        ),
    )
    steps.append(fix_step)
    if isinstance(fix_result, FixPrdResult):
        artifacts["repairable"] = (
            fix_result.fixed_citations_count + fix_result.fixed_types_count
        )

    summary = None
    if report is None:
        steps.append(
            AgentStep(
                id="pm-summary",
                label="Write PM verdict",
                status="skipped",
                summary="skipped: drift audit failed",
            )
        )
    else:
        pm_step, summary = _step(
            "pm-summary",
            "Write PM verdict",
            lambda: summarize_drift_report(report, llm_client=llm_client),
        )
        steps.append(pm_step)

    result = AgentRunResult(
        workflow="spec-review",
        steps=steps,
        artifacts=artifacts,
    )
    if summary is not None:
        result = _collect_summary(result, summary)
    return result


def run_workflow(
    name: WorkflowName,
    *,
    repo_map: RepoMap,
    prd_markdown: str,
    prd_path: str,
    repo_root: Path | None,
    llm_client: LLMClient | None,
) -> AgentRunResult:
    if name == "release-check":
        return run_release_check(
            repo_map=repo_map,
            prd_markdown=prd_markdown,
            prd_path=prd_path,
            repo_root=repo_root,
            llm_client=llm_client,
        )
    return run_spec_review(
        repo_map=repo_map,
        prd_markdown=prd_markdown,
        prd_path=prd_path,
        repo_root=repo_root,
        llm_client=llm_client,
    )
