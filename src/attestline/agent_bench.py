"""Agent benchmark — score recorded agent transcripts against Attestline tasks.

External agents (any MCP client, CLI-driven agent, or human-operated
script) can call the Attestline tool surface. This module defines a small
catalog of benchmark tasks, recomputes ground truth deterministically
from the same engines the tools wrap, and scores each submitted
transcript on four axes:

- ``tool_coverage`` (40%): fraction of the task's required tools called.
- ``call_validity``  (20%): fraction of calls that did not error.
- ``verdict_match``  (30%): fraction of expected ground-truth tokens
  (ship recommendation, status, item counts) present in the final
  answer, matched case-insensitively.
- ``efficiency``     (10%): full credit at or under the task's
  ``efficient_calls`` budget, decaying linearly beyond it.

A *reference agent* — a scripted transcript executed through the real
``AttestlineMCPServer`` JSON-RPC surface — provides the baseline every
external submission is compared against. Scores are deterministic; no
LLM judge is involved.

``attestline_semantic_audit`` is benchmarked with a reduced verdict signal:
claim extraction is deterministic, so the expected token is the claim
count. Per-claim verdicts depend on the configured LLM and are not
scored.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from attestline.checklists import generate_edge_case_checklist
from attestline.drift import check_spec_drift
from attestline.feature_flags import audit_feature_flags_and_rollout
from attestline.llm import summarize_drift_report
from attestline.mcp_server import AttestlineMCPServer
from attestline.models import (
    AgentBenchHistoryEntry,
    AgentBenchReport,
    AgentBenchTaskInfo,
    AgentLeaderboardRow,
    AgentTaskScore,
    AgentToolCallRecord,
    AgentTranscript,
    DriftReport,
    RepoMap,
)
from attestline.release_notes import generate_release_notes_and_coverage
from attestline.semantic_drift import audit_semantic_drift
from attestline.telemetry_verify import verify_telemetry_samples
from attestline.tickets import TicketProvider, audit_ticket_against_repo


class BenchTask:
    """Static definition of one agent benchmark task."""

    __slots__ = (
        "efficient_calls",
        "id",
        "label",
        "prompt",
        "required_tools",
    )

    def __init__(
        self,
        *,
        id: str,
        label: str,
        prompt: str,
        required_tools: tuple[str, ...],
        efficient_calls: int,
    ) -> None:
        self.id = id
        self.label = label
        self.prompt = prompt
        self.required_tools = required_tools
        self.efficient_calls = efficient_calls

    def info(self) -> AgentBenchTaskInfo:
        return AgentBenchTaskInfo(
            id=self.id,
            label=self.label,
            prompt=self.prompt,
            required_tools=list(self.required_tools),
            efficient_calls=self.efficient_calls,
        )


BENCH_TASKS: tuple[BenchTask, ...] = (
    BenchTask(
        id="spec-drift-audit",
        label="Spec drift audit",
        prompt=(
            "Audit the PRD supplied in prd_markdown against the repository "
            "at repo_root using Attestline tools, then report the drift "
            "status and ship recommendation."
        ),
        required_tools=("attestline_drift",),
        efficient_calls=2,
    ),
    BenchTask(
        id="edge-case-checklist",
        label="Edge-case checklist",
        prompt=(
            "Generate an edge-case QA checklist for the repository at "
            "repo_root (using prd_markdown as the spec when provided) and "
            "report the total item count and P0 count."
        ),
        required_tools=("attestline_checklist",),
        efficient_calls=2,
    ),
    BenchTask(
        id="ticket-sync-audit",
        label="Ticket sync audit",
        prompt=(
            "Audit the supplied ticket (ticket_id, ticket_title, "
            "ticket_description, provider) against the repository at "
            "repo_root and report the drift status and alignment score."
        ),
        required_tools=("attestline_ticket_sync",),
        efficient_calls=2,
    ),
    BenchTask(
        id="release-notes-coverage",
        label="Release notes + scope coverage",
        prompt=(
            "Generate release notes and PRD scope coverage for the "
            "repository at repo_root using the unified diff in diff_text, "
            "and report the drift status and coverage percentage."
        ),
        required_tools=("attestline_release_notes",),
        efficient_calls=2,
    ),
    BenchTask(
        id="flag-readiness",
        label="Feature-flag readiness",
        prompt=(
            "Audit the PRD in prd_markdown for feature-flag declarations "
            "and rollout/rollback readiness against the repository at "
            "repo_root, and report the repo flag count and rollback "
            "readiness."
        ),
        required_tools=("attestline_flags",),
        efficient_calls=1,
    ),
    BenchTask(
        id="telemetry-verify",
        label="Telemetry sample verification",
        prompt=(
            "Verify the observed telemetry event samples in telemetry_events "
            "against the indexed telemetry contracts of the repository at "
            "repo_root, and report matched vs observed event counts."
        ),
        required_tools=("attestline_telemetry_verify",),
        efficient_calls=1,
    ),
    BenchTask(
        id="repo-index-report",
        label="Repository index report",
        prompt=(
            "Index the repository at repo_root with Attestline and report "
            "how many models, routes, telemetry events, and ADRs were "
            "found, plus the number of indexed files."
        ),
        required_tools=("attestline_index",),
        efficient_calls=1,
    ),
    BenchTask(
        id="semantic-coverage-audit",
        label="Semantic coverage audit",
        prompt=(
            "Run a semantic drift audit of the PRD in prd_markdown against "
            "the repository at repo_root using Attestline tools, and report "
            "the total number of spec claims evaluated and the coverage "
            "score."
        ),
        required_tools=("attestline_semantic_audit",),
        efficient_calls=2,
    ),
)

_TASKS_BY_ID: dict[str, BenchTask] = {t.id: t for t in BENCH_TASKS}


def bench_task_catalog() -> list[AgentBenchTaskInfo]:
    """Return the public benchmark task catalog."""
    return [t.info() for t in BENCH_TASKS]


def get_bench_task(task_id: str) -> BenchTask | None:
    return _TASKS_BY_ID.get(task_id)


def _norm(text: str) -> str:
    return text.lower().replace("_", " ")


def _expected_tokens(task_id: str, truth: dict[str, Any]) -> list[str]:
    tokens = truth.get("expected_tokens")
    if isinstance(tokens, list):
        return [str(t) for t in tokens]
    return []


def compute_ground_truth(
    task_id: str,
    *,
    repo_map: RepoMap,
    repo_root: Path,
    prd_markdown: str,
    prd_path: str,
    ticket_id: str,
    ticket_title: str,
    ticket_description: str,
    provider: TicketProvider,
    diff_text: str = "",
    telemetry_events: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Recompute deterministic ground truth for a benchmark task."""
    if task_id == "spec-drift-audit":
        report = check_spec_drift(
            prd_markdown,
            repo_map,
            prd_path=prd_path,
            repo_root=repo_root,
        )
        summary = summarize_drift_report(report, llm_client=None)
        return {
            "status": report.status,
            "findings": len(report.findings),
            "fabricated_citations": report.fabricated_citations_count,
            "alignment_score": report.alignment_score.overall_score,
            "ship_recommendation": summary.ship_recommendation,
            "expected_tokens": [summary.ship_recommendation],
        }
    if task_id == "edge-case-checklist":
        checklist = generate_edge_case_checklist(
            repo_map,
            prd_markdown=prd_markdown or None,
            repo_root=repo_root,
        )
        return {
            "total_items": checklist.total_items,
            "p0_count": checklist.p0_count,
            "expected_tokens": [
                str(checklist.total_items),
                str(checklist.p0_count),
            ],
        }
    if task_id == "ticket-sync-audit":
        ticket_report = audit_ticket_against_repo(
            ticket_id,
            ticket_title,
            ticket_description,
            repo_map,
            provider=provider,
            repo_root=repo_root,
        )
        drift = ticket_report.drift_report
        summary = summarize_drift_report(drift, llm_client=None)
        return {
            "status": drift.status,
            "alignment_score": drift.alignment_score.overall_score,
            "ship_recommendation": summary.ship_recommendation,
            "expected_tokens": [
                _norm(drift.status),
                summary.ship_recommendation,
            ],
        }
    if task_id == "release-notes-coverage":
        rn_report = generate_release_notes_and_coverage(
            prd_markdown,
            diff_text,
            repo_map,
            prd_path=prd_path,
            repo_root=repo_root,
        )
        coverage = rn_report.scope_coverage.coverage_percent
        return {
            "drift_status": rn_report.drift_status,
            "alignment_score": rn_report.alignment_score,
            "changed_files_count": rn_report.changed_files_count,
            "coverage_percent": coverage,
            "expected_tokens": [
                _norm(rn_report.drift_status),
                f"{coverage:.0f}",
            ],
        }
    if task_id == "flag-readiness":
        flag_report = audit_feature_flags_and_rollout(prd_markdown, repo_root)
        ready = "yes" if flag_report.rollback_ready else "no"
        return {
            "total_repo_flags": flag_report.total_repo_flags,
            "undocumented_repo_flags": len(flag_report.undocumented_repo_flags),
            "rollback_ready": flag_report.rollback_ready,
            "expected_tokens": [
                str(flag_report.total_repo_flags),
                f"rollback ready: {ready}",
            ],
        }
    if task_id == "telemetry-verify":
        tel_report = verify_telemetry_samples(repo_map, telemetry_events or [])
        return {
            "total_code_events": tel_report.total_code_events,
            "total_observed_events": tel_report.total_observed_events,
            "matched_events": tel_report.matched_events,
            "expected_tokens": [
                str(tel_report.matched_events),
                str(tel_report.total_observed_events),
            ],
        }
    if task_id == "repo-index-report":
        return {
            "models_count": len(repo_map.models),
            "routes_count": len(repo_map.routes),
            "telemetry_count": len(repo_map.telemetry),
            "adrs_count": len(repo_map.adrs),
            "indexed_files_count": len(repo_map.indexed_files),
            "expected_tokens": [
                str(len(repo_map.models)),
                str(len(repo_map.routes)),
                str(len(repo_map.telemetry)),
                str(len(repo_map.adrs)),
            ],
        }
    if task_id == "semantic-coverage-audit":
        sem_report = audit_semantic_drift(
            prd_markdown,
            repo_map,
            prd_path=prd_path,
            repo_root=repo_root,
            llm_client=None,
            embedder=None,
        )
        return {
            "claims_count": len(sem_report.claims),
            "method": sem_report.method,
            # Only the claim count is deterministic; per-claim verdicts
            # depend on the configured LLM and are not scored.
            "expected_tokens": [str(len(sem_report.claims))],
        }
    raise ValueError(f"Unknown benchmark task: {task_id}")


def score_transcript(
    task: BenchTask,
    transcript: AgentTranscript,
    ground_truth: dict[str, Any],
) -> AgentTaskScore:
    """Score one transcript against recomputed ground truth."""
    notes: list[str] = []
    if transcript.task_id != task.id:
        notes.append("transcript task_id does not match the scored task")

    called_tools = [c.tool for c in transcript.calls]
    required = set(task.required_tools)
    hit = required & set(called_tools)
    coverage = len(hit) / len(required) if required else 1.0
    missing = sorted(required - hit)
    if missing:
        notes.append(f"missing required tool(s): {', '.join(missing)}")

    total_calls = len(transcript.calls)
    error_calls = sum(1 for c in transcript.calls if c.is_error)
    validity = (total_calls - error_calls) / total_calls if total_calls else 0.0
    if error_calls:
        notes.append(f"{error_calls}/{total_calls} call(s) returned errors")

    answer_norm = _norm(transcript.final_answer)
    tokens = _expected_tokens(task.id, ground_truth)
    matched = [t for t in tokens if _norm(t) in answer_norm]
    verdict = len(matched) / len(tokens) if tokens else 0.0
    if tokens and len(matched) < len(tokens):
        missing_tokens = [t for t in tokens if _norm(t) not in answer_norm]
        notes.append(f"answer missing expected token(s): {missing_tokens}")
    if not transcript.final_answer.strip():
        notes.append("empty final answer")

    budget = task.efficient_calls
    efficiency = 1.0 if total_calls <= budget else max(0.0, 1.0 - (total_calls - budget) / budget)
    if total_calls > budget:
        notes.append(f"{total_calls} calls exceeds efficient budget of {budget}")

    score = round(100 * (0.4 * coverage + 0.2 * validity + 0.3 * verdict + 0.1 * efficiency))
    return AgentTaskScore(
        task_id=task.id,
        agent=transcript.agent,
        score=score,
        tool_coverage=round(coverage, 4),
        call_validity=round(validity, 4),
        verdict_match=round(verdict, 4),
        efficiency=round(efficiency, 4),
        notes=notes,
    )


def score_agent_runs(
    task_id: str,
    transcripts: list[AgentTranscript],
    ground_truth: dict[str, Any],
) -> AgentBenchReport:
    """Score every transcript for one task and rank agents by score."""
    task = get_bench_task(task_id)
    if task is None:
        raise ValueError(f"Unknown benchmark task: {task_id}")
    scores = [score_transcript(task, t, ground_truth) for t in transcripts]
    ranking = [s.agent for s in sorted(scores, key=lambda s: (-s.score, s.agent))]
    # De-duplicate while preserving rank order.
    seen: set[str] = set()
    deduped: list[str] = []
    for agent in ranking:
        if agent not in seen:
            seen.add(agent)
            deduped.append(agent)
    ranking = deduped
    return AgentBenchReport(
        task_id=task_id,
        ground_truth=ground_truth,
        scores=scores,
        ranking=ranking,
    )


def _mcp_call(
    server: AttestlineMCPServer,
    request_id: int,
    tool: str,
    arguments: dict[str, Any],
) -> tuple[dict[str, Any] | None, bool]:
    """Execute one tools/call and return (payload, is_error)."""
    response = server.handle_request(
        {
            "jsonrpc": "2.0",
            "id": request_id,
            "method": "tools/call",
            "params": {"name": tool, "arguments": arguments},
        }
    )
    if response is None:
        return None, True
    result = response.get("result")
    if not isinstance(result, dict):
        return None, True
    content = result.get("content")
    is_error = bool(result.get("isError"))
    if not isinstance(content, list) or not content:
        return None, is_error
    text = content[0].get("text") if isinstance(content[0], dict) else None
    if not isinstance(text, str):
        return None, is_error
    try:
        return json.loads(text), is_error
    except json.JSONDecodeError:
        return None, True


def _reference_script(
    task_id: str,
    *,
    repo_root: str,
    prd_markdown: str,
    prd_path: str,
    ticket_id: str,
    ticket_title: str,
    ticket_description: str,
    provider: TicketProvider,
    diff_text: str,
    telemetry_events: list[dict[str, Any]],
) -> list[tuple[str, dict[str, Any]]]:
    index_call = ("attestline_index", {"repo_root": repo_root})
    if task_id == "spec-drift-audit":
        return [
            index_call,
            (
                "attestline_drift",
                {
                    "repo_root": repo_root,
                    "prd_markdown": prd_markdown,
                    "prd_path": prd_path,
                },
            ),
        ]
    if task_id == "edge-case-checklist":
        args: dict[str, Any] = {"repo_root": repo_root}
        if prd_markdown:
            args["prd_markdown"] = prd_markdown
        return [index_call, ("attestline_checklist", args)]
    if task_id == "ticket-sync-audit":
        return [
            index_call,
            (
                "attestline_ticket_sync",
                {
                    "repo_root": repo_root,
                    "ticket_id": ticket_id,
                    "title": ticket_title,
                    "description": ticket_description,
                    "provider": provider,
                },
            ),
        ]
    if task_id == "release-notes-coverage":
        return [
            index_call,
            (
                "attestline_release_notes",
                {
                    "repo_root": repo_root,
                    "prd_markdown": prd_markdown,
                    "diff_text": diff_text,
                    "prd_path": prd_path,
                },
            ),
        ]
    if task_id == "flag-readiness":
        return [
            (
                "attestline_flags",
                {"prd_markdown": prd_markdown, "repo_root": repo_root},
            )
        ]
    if task_id == "telemetry-verify":
        return [
            (
                "attestline_telemetry_verify",
                {
                    "repo_root": repo_root,
                    "events": telemetry_events,
                },
            )
        ]
    if task_id == "repo-index-report":
        return [index_call]
    if task_id == "semantic-coverage-audit":
        return [
            index_call,
            (
                "attestline_semantic_audit",
                {
                    "repo_root": repo_root,
                    "prd_markdown": prd_markdown,
                    "prd_path": prd_path,
                },
            ),
        ]
    raise ValueError(f"Unknown benchmark task: {task_id}")


def _reference_answer(task_id: str, last_payload: dict[str, Any] | None) -> str:
    """Synthesize the reference agent's final answer from tool output."""
    if last_payload is None:
        return "Benchmark task could not be completed: tool call failed."
    if task_id == "spec-drift-audit":
        try:
            report = DriftReport.model_validate(last_payload)
        except Exception:  # noqa: BLE001 — fall back to raw fields
            status = str(last_payload.get("status", "unknown"))
            findings = last_payload.get("findings")
            n = len(findings) if isinstance(findings, list) else "?"
            return f"Drift audit: status {status}, findings {n}."
        summary = summarize_drift_report(report, llm_client=None)
        return (
            f"Drift audit verdict: {summary.ship_recommendation}. "
            f"Status: {report.status}. Findings: {len(report.findings)}."
        )
    if task_id == "edge-case-checklist":
        total = last_payload.get("total_items", "?")
        p0 = last_payload.get("p0_count", "?")
        return f"Edge-case checklist: {total} items, {p0} P0."
    if task_id == "ticket-sync-audit":
        drift = last_payload.get("drift_report")
        status = "unknown"
        score = "?"
        if isinstance(drift, dict):
            status = str(drift.get("status", "unknown"))
            alignment = drift.get("alignment_score")
            if isinstance(alignment, dict):
                score = str(alignment.get("overall_score", "?"))
        return f"Ticket audit verdict: drift status {status}, alignment score {score}/100."
    if task_id == "release-notes-coverage":
        drift_status = str(last_payload.get("drift_status", "unknown"))
        coverage = last_payload.get("scope_coverage")
        cov = "?"
        if isinstance(coverage, dict):
            cov = f"{float(coverage.get('coverage_percent', 0.0)):.0f}"
        changed = last_payload.get("changed_files_count", "?")
        return (
            f"Release notes generated: {changed} changed file(s), "
            f"PRD coverage {cov}%, drift status {drift_status}."
        )
    if task_id == "flag-readiness":
        total = last_payload.get("total_repo_flags", "?")
        rb = bool(last_payload.get("rollback_ready", False))
        return f"Flag audit: {total} repo flag(s). Rollback ready: {'yes' if rb else 'no'}."
    if task_id == "telemetry-verify":
        matched = last_payload.get("matched_events", "?")
        observed = last_payload.get("total_observed_events", "?")
        code = last_payload.get("total_code_events", "?")
        return (
            f"Telemetry verification: {matched}/{observed} observed "
            f"events matched {code} code event(s)."
        )
    if task_id == "repo-index-report":
        models = last_payload.get("models")
        routes = last_payload.get("routes")
        telemetry = last_payload.get("telemetry")
        adrs = last_payload.get("adrs")
        files = last_payload.get("indexed_files")
        return (
            f"Repo index: {len(models) if isinstance(models, list) else '?'} "
            f"models, {len(routes) if isinstance(routes, list) else '?'} "
            f"routes, {len(telemetry) if isinstance(telemetry, list) else '?'} "
            f"telemetry events, {len(adrs) if isinstance(adrs, list) else '?'} "
            f"ADRs across "
            f"{len(files) if isinstance(files, list) else '?'} indexed files."
        )
    if task_id == "semantic-coverage-audit":
        claims = last_payload.get("claims")
        n_claims = len(claims) if isinstance(claims, list) else "?"
        coverage = last_payload.get("coverage_score", "?")
        method = str(last_payload.get("method", "?"))
        return (
            f"Semantic audit: {n_claims} claims evaluated, coverage {coverage}%, method {method}."
        )
    return "Benchmark task completed."


def run_reference_agent(
    task_id: str,
    *,
    repo_root: Path,
    prd_markdown: str = "",
    prd_path: str = "PRD.md",
    ticket_id: str = "",
    ticket_title: str = "",
    ticket_description: str = "",
    provider: TicketProvider = "linear",
    diff_text: str = "",
    telemetry_events: list[dict[str, Any]] | None = None,
    server: AttestlineMCPServer | None = None,
) -> AgentTranscript:
    """Execute the reference (oracle) agent for a task via the MCP surface.

    The script is fixed and deterministic; every call goes through the
    real ``tools/call`` JSON-RPC handler so the transcript reflects
    actual tool behavior, including errors.
    """
    task = get_bench_task(task_id)
    if task is None:
        raise ValueError(f"Unknown benchmark task: {task_id}")
    mcp = server if server is not None else AttestlineMCPServer()
    script = _reference_script(
        task_id,
        repo_root=str(repo_root),
        prd_markdown=prd_markdown,
        prd_path=prd_path,
        ticket_id=ticket_id,
        ticket_title=ticket_title,
        ticket_description=ticket_description,
        provider=provider,
        diff_text=diff_text,
        telemetry_events=telemetry_events or [],
    )
    calls: list[AgentToolCallRecord] = []
    last_payload: dict[str, Any] | None = None
    for idx, (tool, arguments) in enumerate(script, start=1):
        payload, is_error = _mcp_call(mcp, idx, tool, arguments)
        calls.append(
            AgentToolCallRecord(
                tool=tool,
                is_error=is_error,
                arguments={k: v for k, v in arguments.items() if k != "prd_markdown"},
            )
        )
        if not is_error and isinstance(payload, dict):
            last_payload = payload
    return AgentTranscript(
        agent="attestline-reference",
        task_id=task_id,
        calls=calls,
        final_answer=_reference_answer(task_id, last_payload),
    )


def build_agent_leaderboard(
    entries: list[AgentBenchHistoryEntry],
) -> list[AgentLeaderboardRow]:
    """Aggregate scoring history into a per-agent leaderboard.

    ``entries`` must be newest-first (the audit query contract). For each
    agent the *latest* score per task is kept — repeat runs improve the
    record rather than diluting it — then rows are ranked by mean score
    across covered tasks, ties broken by agent name. ``total_runs`` counts
    every recorded scoring event for transparency.
    """
    latest: dict[tuple[str, str], AgentTaskScore] = {}
    runs: dict[str, int] = {}
    for entry in entries:
        for score in entry.scores:
            runs[score.agent] = runs.get(score.agent, 0) + 1
            key = (score.agent, score.task_id)
            if key not in latest:
                latest[key] = score

    by_agent: dict[str, list[AgentTaskScore]] = {}
    for (agent, _task_id), score in latest.items():
        by_agent.setdefault(agent, []).append(score)

    rows: list[AgentLeaderboardRow] = []
    for agent, scores in by_agent.items():
        mean = sum(s.score for s in scores) / len(scores)
        best = max(scores, key=lambda s: (s.score, s.task_id))
        worst = min(scores, key=lambda s: (s.score, s.task_id))
        rows.append(
            AgentLeaderboardRow(
                agent=agent,
                tasks_covered=len(scores),
                mean_score=round(mean, 1),
                best_task=best.task_id,
                worst_task=worst.task_id,
                total_runs=runs.get(agent, 0),
                task_scores={s.task_id: s.score for s in scores},
            )
        )
    rows.sort(key=lambda r: (-r.mean_score, r.agent))
    return rows
