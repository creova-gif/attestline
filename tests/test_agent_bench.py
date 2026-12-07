"""Tests for the agent benchmark harness (external-agent scoring)."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from api.server import create_app
from attestline.agent_bench import (
    BENCH_TASKS,
    bench_task_catalog,
    build_agent_leaderboard,
    compute_ground_truth,
    get_bench_task,
    run_reference_agent,
    score_agent_runs,
    score_transcript,
)
from attestline.audit_log import FileAuditStore
from attestline.eval_runner import SEEDED_PRD_MD, _build_eval_fixture
from attestline.indexer import index_repository
from attestline.mcp_server import AttestlineMCPServer
from attestline.models import (
    AgentBenchHistoryEntry,
    AgentTaskScore,
    AgentToolCallRecord,
    AgentTranscript,
)
from attestline.tenancy import OrgRegistry

ADMIN = {"Authorization": "Bearer admintoken"}


def _fixture(tmp_path: Path) -> tuple[Path, object]:
    root = tmp_path / "repo"
    root.mkdir()
    _build_eval_fixture(root)
    return root, index_repository(root)


def test_catalog_lists_all_tasks() -> None:
    catalog = bench_task_catalog()
    assert [t.id for t in catalog] == [t.id for t in BENCH_TASKS]
    assert len(catalog) == 8
    assert all(t.required_tools for t in catalog)


def test_reference_agent_new_tasks(tmp_path: Path) -> None:
    root, _repo_map = _fixture(tmp_path)
    server = AttestlineMCPServer()

    rn = run_reference_agent(
        "release-notes-coverage",
        repo_root=root,
        prd_markdown=SEEDED_PRD_MD,
        prd_path="eval.md",
        diff_text=(
            "diff --git a/app/models.py b/app/models.py\n"
            "@@ -1,3 +1,4 @@\n"
            "+class ExtraModel(BaseModel):\n"
            "+    pass\n"
        ),
        server=server,
    )
    assert "attestline_release_notes" in [c.tool for c in rn.calls]
    assert rn.final_answer
    assert not any(c.is_error for c in rn.calls)

    flags = run_reference_agent(
        "flag-readiness",
        repo_root=root,
        prd_markdown=SEEDED_PRD_MD,
        server=server,
    )
    assert [c.tool for c in flags.calls] == ["attestline_flags"]
    assert "Rollback ready:" in flags.final_answer

    tel = run_reference_agent(
        "telemetry-verify",
        repo_root=root,
        telemetry_events=[{"event_name": "plan_viewed", "properties": {}}],
        server=server,
    )
    assert "attestline_telemetry_verify" in [c.tool for c in tel.calls]
    assert tel.final_answer

    idx = run_reference_agent(
        "repo-index-report",
        repo_root=root,
        server=server,
    )
    assert [c.tool for c in idx.calls] == ["attestline_index"]
    assert "Repo index:" in idx.final_answer
    assert not any(c.is_error for c in idx.calls)

    sem = run_reference_agent(
        "semantic-coverage-audit",
        repo_root=root,
        prd_markdown=SEEDED_PRD_MD,
        prd_path="eval.md",
        server=server,
    )
    assert [c.tool for c in sem.calls] == ["attestline_index", "attestline_semantic_audit"]
    assert "Semantic audit:" in sem.final_answer
    assert not any(c.is_error for c in sem.calls)


def test_reference_agent_scores_100_on_drift_task(tmp_path: Path) -> None:
    root, repo_map = _fixture(tmp_path)
    server = AttestlineMCPServer()
    transcript = run_reference_agent(
        "spec-drift-audit",
        repo_root=root,
        prd_markdown=SEEDED_PRD_MD,
        prd_path="eval.md",
        server=server,
    )
    assert transcript.agent == "attestline-reference"
    assert transcript.task_id == "spec-drift-audit"
    tools = [c.tool for c in transcript.calls]
    assert "attestline_drift" in tools
    assert all(not c.is_error for c in transcript.calls)
    assert "hold" in transcript.final_answer.lower()

    truth = compute_ground_truth(
        "spec-drift-audit",
        repo_map=repo_map,  # type: ignore[arg-type]
        repo_root=root,
        prd_markdown=SEEDED_PRD_MD,
        prd_path="eval.md",
        ticket_id="",
        ticket_title="",
        ticket_description="",
        provider="linear",
    )
    score = score_transcript(get_bench_task("spec-drift-audit"), transcript, truth)  # type: ignore[arg-type]
    assert score.score == 100
    assert score.tool_coverage == 1.0
    assert score.verdict_match == 1.0


def test_semantic_task_scores_100_for_reference(tmp_path: Path) -> None:
    root, repo_map = _fixture(tmp_path)
    server = AttestlineMCPServer()
    transcript = run_reference_agent(
        "semantic-coverage-audit",
        repo_root=root,
        prd_markdown=SEEDED_PRD_MD,
        prd_path="eval.md",
        server=server,
    )
    truth = compute_ground_truth(
        "semantic-coverage-audit",
        repo_map=repo_map,  # type: ignore[arg-type]
        repo_root=root,
        prd_markdown=SEEDED_PRD_MD,
        prd_path="eval.md",
        ticket_id="",
        ticket_title="",
        ticket_description="",
        provider="linear",
    )
    task = get_bench_task("semantic-coverage-audit")
    assert task is not None
    score = score_transcript(task, transcript, truth)
    assert score.score == 100
    assert score.verdict_match == 1.0


def test_weak_transcript_scores_low(tmp_path: Path) -> None:
    root, repo_map = _fixture(tmp_path)
    truth = compute_ground_truth(
        "spec-drift-audit",
        repo_map=repo_map,  # type: ignore[arg-type]
        repo_root=root,
        prd_markdown=SEEDED_PRD_MD,
        prd_path="eval.md",
        ticket_id="",
        ticket_title="",
        ticket_description="",
        provider="linear",
    )
    weak = AgentTranscript(
        agent="external-agent",
        task_id="spec-drift-audit",
        calls=[
            AgentToolCallRecord(tool="attestline_index", is_error=False),
            AgentToolCallRecord(tool="attestline_semantic_audit", is_error=True),
        ],
        final_answer="I think it is probably fine, ship it.",
    )
    score = score_transcript(get_bench_task("spec-drift-audit"), weak, truth)  # type: ignore[arg-type]
    assert score.score < 50
    assert score.tool_coverage == 0.0
    assert score.call_validity == 0.5
    assert any("missing required" in n for n in score.notes)


def test_score_agent_runs_ranking(tmp_path: Path) -> None:
    root, repo_map = _fixture(tmp_path)
    server = AttestlineMCPServer()
    ref = run_reference_agent(
        "edge-case-checklist",
        repo_root=root,
        prd_markdown=SEEDED_PRD_MD,
        prd_path="eval.md",
        server=server,
    )
    truth = compute_ground_truth(
        "edge-case-checklist",
        repo_map=repo_map,  # type: ignore[arg-type]
        repo_root=root,
        prd_markdown=SEEDED_PRD_MD,
        prd_path="eval.md",
        ticket_id="",
        ticket_title="",
        ticket_description="",
        provider="linear",
    )
    weak = AgentTranscript(
        agent="weak-agent",
        task_id="edge-case-checklist",
        calls=[],
        final_answer="no idea",
    )
    report = score_agent_runs("edge-case-checklist", [ref, weak], truth)
    assert report.ranking[0] == "attestline-reference"
    assert report.ground_truth["total_items"] == truth["total_items"]
    by_agent = {s.agent: s for s in report.scores}
    assert by_agent["attestline-reference"].score == 100
    assert by_agent["weak-agent"].score < 50


def test_ticket_sync_reference_agent(tmp_path: Path) -> None:
    root, _repo_map = _fixture(tmp_path)
    transcript = run_reference_agent(
        "ticket-sync-audit",
        repo_root=root,
        ticket_id="ENG-1",
        ticket_title="Add billing export",
        ticket_description=SEEDED_PRD_MD,
        provider="linear",
        server=AttestlineMCPServer(),
    )
    assert "attestline_ticket_sync" in [c.tool for c in transcript.calls]
    assert transcript.final_answer


def test_unknown_task_rejected(tmp_path: Path) -> None:
    root, _repo_map = _fixture(tmp_path)
    assert get_bench_task("nope") is None
    with pytest.raises(ValueError):
        run_reference_agent("nope", repo_root=root)
    with pytest.raises(ValueError):
        score_agent_runs("nope", [], {})


def test_endpoints_require_auth_and_score(tmp_path: Path) -> None:
    root, _repo_map = _fixture(tmp_path)
    reg = OrgRegistry(tmp_path / "orgs.json")
    reg.create_org("acme", org_id="acme")
    app = create_app(
        api_token="admintoken",
        org_registry=reg,
        allowed_workspace_root=tmp_path,
        audit_store=FileAuditStore(tmp_path / "audit.jsonl"),
    )
    client = TestClient(app)

    assert client.get("/v1/bench/agents/tasks").status_code == 401
    tasks = client.get("/v1/bench/agents/tasks", headers=ADMIN)
    assert tasks.status_code == 200
    assert len(tasks.json()) == 8

    ref = client.post(
        "/v1/bench/agents/reference",
        json={
            "task_id": "spec-drift-audit",
            "repo_root": str(root),
            "prd_markdown": SEEDED_PRD_MD,
            "prd_path": "eval.md",
        },
        headers=ADMIN,
    )
    assert ref.status_code == 200
    transcript = ref.json()
    assert transcript["agent"] == "attestline-reference"

    scored = client.post(
        "/v1/bench/agents/score",
        json={
            "task_id": "spec-drift-audit",
            "repo_root": str(root),
            "prd_markdown": SEEDED_PRD_MD,
            "prd_path": "eval.md",
            "transcripts": [transcript],
        },
        headers=ADMIN,
    )
    assert scored.status_code == 200
    body = scored.json()
    assert body["ranking"] == ["attestline-reference"]
    assert body["scores"][0]["score"] == 100

    history = client.get("/v1/bench/agents/history", headers=ADMIN)
    assert history.status_code == 200
    hbody = history.json()
    assert hbody["configured"] is True
    assert len(hbody["entries"]) == 1
    assert hbody["entries"][0]["task_id"] == "spec-drift-audit"
    assert hbody["entries"][0]["scores"][0]["agent"] == "attestline-reference"

    board = client.get("/v1/bench/agents/leaderboard", headers=ADMIN)
    assert board.status_code == 200
    bbody = board.json()
    assert bbody["configured"] is True
    assert len(bbody["rows"]) == 1
    assert bbody["rows"][0]["agent"] == "attestline-reference"
    assert bbody["rows"][0]["mean_score"] == 100
    assert bbody["rows"][0]["tasks_covered"] == 1

    bad = client.post(
        "/v1/bench/agents/reference",
        json={"task_id": "bogus", "repo_root": str(root)},
        headers=ADMIN,
    )
    assert bad.status_code == 404


def test_leaderboard_latest_score_wins_and_ranks() -> None:
    def score(agent: str, task: str, value: float) -> AgentTaskScore:
        return AgentTaskScore(
            task_id=task,
            agent=agent,
            score=int(value),
            tool_coverage=1.0,
            call_validity=1.0,
            verdict_match=1.0,
            efficiency=1.0,
        )

    entries = [
        # newest-first: codex improved on task-a since the older 40
        AgentBenchHistoryEntry(
            timestamp="2026-01-02T00:00:00Z",
            task_id="task-a",
            transcript_count=1,
            scores=[score("codex", "task-a", 90)],
        ),
        AgentBenchHistoryEntry(
            timestamp="2026-01-01T00:00:00Z",
            task_id="task-a",
            transcript_count=1,
            scores=[score("codex", "task-a", 40)],
        ),
        AgentBenchHistoryEntry(
            timestamp="2026-01-02T00:00:00Z",
            task_id="task-b",
            transcript_count=1,
            scores=[score("codex", "task-b", 60), score("claude", "task-b", 80)],
        ),
    ]
    rows = build_agent_leaderboard(entries)
    assert [r.agent for r in rows] == ["claude", "codex"]
    codex = rows[1]
    assert codex.tasks_covered == 2
    assert codex.mean_score == 75.0  # latest task-a (90) + task-b (60)
    assert codex.best_task == "task-a"
    assert codex.worst_task == "task-b"
    assert codex.total_runs == 3
    assert codex.task_scores == {"task-a": 90, "task-b": 60}
    claude = rows[0]
    assert claude.mean_score == 80.0
    assert claude.tasks_covered == 1
    assert claude.task_scores == {"task-b": 80}


def test_leaderboard_empty() -> None:
    assert build_agent_leaderboard([]) == []
