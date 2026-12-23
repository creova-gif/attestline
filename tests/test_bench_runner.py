"""Tests for the external-agent bench runner (no live agent CLIs)."""

from __future__ import annotations

import email.message
import io
import json
import shutil
import subprocess
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

import pytest

from attestline.bench_runner import (
    BENCH_AGENTS,
    _claude_command,
    _codex_command,
    _cursor_command,
    _goose_command,
    _parse_claude_events,
    _parse_codex_events,
    _parse_cursor_events,
    _parse_gemini_events,
    _parse_goose_events,
    _subprocess_env,
    bench_agent_ids,
    build_task_prompt,
    fetch_agent_leaderboard,
    submit_agent_score,
)
from attestline.cli import main
from attestline.models import AgentToolCallRecord, AgentTranscript

CODEX_STREAM = "\n".join(  # noqa: FLY002 — fixture lines are not f-strings
    [
        '{"type":"thread.started","thread_id":"t1"}',
        '{"type":"turn.started"}',
        (
            '{"type":"item.completed","item":{"id":"i1","type":"mcp_tool_call",'
            '"server":"attestline","tool":"attestline_index",'
            '"arguments":{"repo_root":"/repo"},"result":null,"error":null,'
            '"status":"in_progress"}}'
        ),
        (
            '{"type":"item.completed","item":{"id":"i1","type":"mcp_tool_call",'
            '"server":"attestline","tool":"attestline_index",'
            '"arguments":{"repo_root":"/repo"},"result":{"content":[]},'
            '"error":null,"status":"completed"}}'
        ),
        (
            '{"type":"item.completed","item":{"id":"i2","type":"mcp_tool_call",'
            '"server":"attestline","tool":"attestline_drift",'
            '"arguments":{"repo_root":"/repo","prd_markdown":"x"},'
            '"result":null,"error":"boom","status":"failed"}}'
        ),
        '{"type":"item.completed","item":{"id":"i3","type":"agent_message","text":"first"}}',
        '{"type":"item.completed","item":{"id":"i4","type":"agent_message","text":"final answer"}}',
        "not json at all",
        '{"type":"turn.completed","usage":{"input_tokens":1}}',
    ]
)

CLAUDE_STREAM = "\n".join(  # noqa: FLY002 — fixture lines are not f-strings
    [
        '{"type":"system","subtype":"init"}',
        (
            '{"type":"assistant","message":{"content":['
            '{"type":"tool_use","id":"tu1","name":"mcp__attestline__attestline_index",'
            '"input":{"repo_root":"/repo"}},'
            '{"type":"tool_use","id":"tu2","name":"Bash","input":{"command":"ls"}}'
            "]}}"
        ),
        (
            '{"type":"user","message":{"content":['
            '{"type":"tool_result","tool_use_id":"tu1","is_error":false,'
            '"content":"ok"}'
            "]}}"
        ),
        (
            '{"type":"assistant","message":{"content":['
            '{"type":"tool_use","id":"tu3","name":"mcp__attestline__attestline_drift",'
            '"input":{"repo_root":"/repo","prd_markdown":"x"}}'
            "]}}"
        ),
        (
            '{"type":"user","message":{"content":['
            '{"type":"tool_result","tool_use_id":"tu3","is_error":true,'
            '"content":"err"}'
            "]}}"
        ),
        (
            '{"type":"result","subtype":"success","result":"done",'
            '"total_cost_usd":0.0123,"duration_ms":4567}'
        ),
    ]
)


def test_agent_registry() -> None:
    assert set(bench_agent_ids()) == {"claude", "codex", "cursor-agent", "gemini", "goose"}
    assert all(spec.id in BENCH_AGENTS for spec in BENCH_AGENTS.values())


def test_build_task_prompt_includes_inputs() -> None:
    prompt = build_task_prompt(
        "spec-drift-audit",
        repo_root=Path("/repo"),
        prd_markdown="# Spec\n- thing",
        prd_path="SPEC.md",
    )
    assert "spec-drift-audit" not in prompt  # prompt text, not id
    assert "/repo" in prompt
    assert "# Spec" in prompt
    assert "SPEC.md" in prompt
    assert "attestline" in prompt


def test_build_task_prompt_unknown_task() -> None:
    with pytest.raises(ValueError, match="Unknown benchmark task"):
        build_task_prompt("nope", repo_root=Path("."))


def test_build_task_prompt_manual_arm() -> None:
    prompt = build_task_prompt(
        "spec-drift-audit",
        repo_root=Path("/repo"),
        attestline_tools=False,
    )
    assert "file and shell" in prompt
    assert "MCP" in prompt
    assert "server 'attestline'" not in prompt
    assert "/repo" in prompt


def test_manual_arm_drops_mcp_wiring() -> None:
    workdir = Path("/tmp/wd")
    assert "--with-extension" in _goose_command("t")
    assert "--with-extension" not in _goose_command("t", manual=True)

    equipped = " ".join(_codex_command("t", workdir=workdir))
    manual = " ".join(_codex_command("t", workdir=workdir, manual=True))
    assert "mcp_servers" in equipped and "mcp_servers" not in manual

    equipped_cl = _claude_command(
        "t", workdir=workdir, repo_root=Path("/r"), mcp_config_path=Path("/tmp/m.json")
    )
    manual_cl = _claude_command(
        "t", workdir=workdir, repo_root=Path("/r"), mcp_config_path=None
    )
    assert "--mcp-config" in equipped_cl
    assert "--mcp-config" not in manual_cl
    assert "--strict-mcp-config" not in manual_cl

    assert "--approve-mcps" in _cursor_command("t", workdir=workdir)
    assert "--approve-mcps" not in _cursor_command("t", workdir=workdir, manual=True)


def test_parse_codex_events() -> None:
    t = _parse_codex_events(CODEX_STREAM, agent="Codex CLI", task_id="repo-index-report")
    # in_progress + completed for i1 dedupe to one call; i2 failed is an error
    assert [c.tool for c in t.calls] == ["attestline_index", "attestline_drift"]
    assert t.calls[0].is_error is False
    assert t.calls[1].is_error is True
    assert t.calls[0].arguments == {"repo_root": "/repo"}
    assert t.final_answer == "final answer"  # last agent_message wins
    assert t.latency_ms is None


def test_parse_claude_events() -> None:
    t = _parse_claude_events(CLAUDE_STREAM, agent="Claude Code", task_id="x")
    # non-MCP tool_use (Bash) is excluded
    assert [c.tool for c in t.calls] == ["attestline_index", "attestline_drift"]
    assert t.calls[0].is_error is False
    assert t.calls[1].is_error is True
    assert t.final_answer == "done"
    assert t.cost_usd == pytest.approx(0.0123)
    assert t.latency_ms == 4567


CURSOR_STREAM = "\n".join(  # noqa: FLY002 — fixture lines are not f-strings
    [
        '{"type":"system","subtype":"init"}',
        (
            '{"type":"assistant","message":{"content":['
            '{"type":"tool_use","id":"cu1","name":"attestline_attestline_index",'
            '"input":{"repo_root":"/repo"}},'
            '{"type":"tool_use","id":"cu2","name":"Shell","input":{"command":"ls"}}'
            "]}}"
        ),
        (
            '{"type":"user","message":{"content":['
            '{"type":"tool_result","tool_use_id":"cu1","is_error":false,'
            '"content":"ok"}'
            "]}}"
        ),
        (
            '{"type":"assistant","message":{"content":['
            '{"type":"tool_use","id":"cu3","name":"mcp_attestline_attestline_drift",'
            '"input":{"repo_root":"/repo"}}'
            "]}}"
        ),
        (
            '{"type":"user","message":{"content":['
            '{"type":"tool_result","tool_use_id":"cu3","is_error":true,'
            '"content":"err"}'
            "]}}"
        ),
        ('{"type":"result","subtype":"success","result":"cursor done","duration_ms":1234}'),
    ]
)

GEMINI_STREAM = "\n".join(  # noqa: FLY002 — fixture lines are not f-strings
    [
        '{"type":"init","timestamp":"2026-01-01T00:00:00Z"}',
        (
            '{"type":"tool_use","tool_name":"attestline_attestline_index",'
            '"parameters":{"repo_root":"/repo"}}'
        ),
        '{"type":"tool_result","status":"success","output":"ok"}',
        (
            '{"type":"tool_use","tool_name":"attestline_attestline_drift",'
            '"parameters":{"repo_root":"/repo"}}'
        ),
        '{"type":"tool_result","status":"error","error":"boom"}',
        '{"type":"message","role":"assistant","content":"working on it"}',
        '{"type":"result","response":"gemini final","stats":{}}',
    ]
)

GOOSE_STREAM = "\n".join(  # noqa: FLY002 — fixture lines are not f-strings
    [
        # First stream chunk of message m1 (re-emitted below as it accumulates)
        (
            '{"type":"message","message":{"role":"assistant","id":"m1","created":1,'
            '"content":[{"type":"text","text":"Let me"}]}}'
        ),
        (
            '{"type":"message","message":{"role":"assistant","id":"m1","created":1,'
            '"content":[{"type":"text","text":"Let me check the index."},'
            '{"type":"toolRequest","id":"req1","toolCall":{"status":"success",'
            '"value":{"name":"attestline__attestline_index",'
            '"arguments":{"repo_root":"/repo"}}}}]}}'
        ),
        (
            '{"type":"message","message":{"role":"user","id":"m2","created":2,'
            '"content":[{"type":"toolResponse","id":"req1","toolResult":'
            '{"status":"success","value":{"content":[]}}}]}}'
        ),
        (
            '{"type":"message","message":{"role":"assistant","id":"m3","created":3,'
            '"content":[{"type":"toolRequest","id":"req2","toolCall":'
            '{"status":"success","value":{"name":"attestline__attestline_drift",'
            '"arguments":{"repo_root":"/repo","prd_markdown":"x"}}}}]}}'
        ),
        (
            '{"type":"message","message":{"role":"user","id":"m4","created":4,'
            '"content":[{"type":"toolResponse","id":"req2","toolResult":'
            '{"status":"error","error":"boom"}}]}}'
        ),
        (
            '{"type":"message","message":{"role":"assistant","id":"m5","created":5,'
            '"content":[{"type":"text","text":"goose final"}]}}'
        ),
        '{"type":"notification","extension_id":"attestline","message":"log line"}',
        '{"type":"complete","total_tokens":123,"cost_usd":0.0042}',
    ]
)


def test_parse_cursor_events() -> None:
    t = _parse_cursor_events(CURSOR_STREAM, agent="Cursor Agent", task_id="x")
    # non-attestline tools (Shell) excluded; names normalized from agent prefixes
    assert [c.tool for c in t.calls] == ["attestline_index", "attestline_drift"]
    assert t.calls[0].is_error is False
    assert t.calls[1].is_error is True
    assert t.final_answer == "cursor done"
    assert t.latency_ms == 1234


def test_parse_gemini_events() -> None:
    t = _parse_gemini_events(GEMINI_STREAM, agent="Gemini CLI", task_id="x")
    assert [c.tool for c in t.calls] == ["attestline_index", "attestline_drift"]
    assert t.calls[0].is_error is False
    assert t.calls[1].is_error is True
    assert t.calls[0].arguments == {"repo_root": "/repo"}
    assert t.final_answer == "gemini final"


def test_parse_gemini_events_falls_back_to_assistant_text() -> None:
    stream = "\n".join(  # noqa: FLY002 — fixture lines are not f-strings
        [
            '{"type":"message","role":"assistant","content":"first"}',
            '{"type":"message","role":"assistant","content":"last text"}',
        ]
    )
    t = _parse_gemini_events(stream, agent="Gemini CLI", task_id="x")
    assert t.final_answer == "last text"


def test_parse_goose_events() -> None:
    t = _parse_goose_events(GOOSE_STREAM, agent="Goose", task_id="x")
    # Tool requests dedupe across re-emitted message chunks; goose's
    # extension__tool prefix normalizes back to attestline_*.
    assert [c.tool for c in t.calls] == ["attestline_index", "attestline_drift"]
    assert t.calls[0].is_error is False
    assert t.calls[1].is_error is True
    assert t.calls[1].arguments == {"repo_root": "/repo", "prd_markdown": "x"}
    assert t.final_answer == "goose final"
    assert t.cost_usd == pytest.approx(0.0042)


def test_parse_goose_events_falls_back_to_error_frame() -> None:
    # Mid-stream provider failures arrive as error frames, not a nonzero rc.
    stream = "\n".join(  # noqa: FLY002 — fixture lines are not f-strings
        [
            '{"type":"message","message":{"role":"assistant","id":"m1","content":[]}}',
            '{"type":"error","error":"credit balance is too low"}',
        ]
    )
    t = _parse_goose_events(stream, agent="Goose", task_id="x")
    assert t.calls == []
    assert t.final_answer == "credit balance is too low"


def test_subprocess_env_defaults_ollama_host_for_goose(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Ollama is IPv4-only; macOS resolves `localhost` to ::1 so goose cannot
    # connect unless OLLAMA_HOST pins 127.0.0.1 (defaulted, never overridden).
    monkeypatch.delenv("OLLAMA_HOST", raising=False)
    monkeypatch.setenv("GOOSE_PROVIDER", "ollama")
    assert _subprocess_env("goose")["OLLAMA_HOST"] == "http://127.0.0.1:11434"
    monkeypatch.setenv("OLLAMA_HOST", "http://10.0.0.5:11434")
    assert _subprocess_env("goose")["OLLAMA_HOST"] == "http://10.0.0.5:11434"


def test_subprocess_env_leaves_other_providers_and_agents(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("OLLAMA_HOST", raising=False)
    monkeypatch.setenv("GOOSE_PROVIDER", "anthropic")
    assert "OLLAMA_HOST" not in _subprocess_env("goose")
    monkeypatch.setenv("GOOSE_PROVIDER", "ollama")
    assert "OLLAMA_HOST" not in _subprocess_env("codex")


def test_parse_events_ignores_garbage() -> None:
    t = _parse_codex_events("garbage\n{}\n[]\n", agent="a", task_id="t")
    assert t.calls == []
    assert t.final_answer == ""


def test_cli_bench_run_unknown_agent_on_path(monkeypatch: pytest.MonkeyPatch) -> None:
    # 'codex' may exist on this machine; force unavailability deterministically.
    monkeypatch.setattr("attestline.cli.agent_available", lambda _a: False)
    code = main(
        [
            "bench-run",
            "--agent",
            "codex",
            "--task",
            "repo-index-report",
            "--repo-root",
            ".",
        ]
    )
    assert code == 2


def test_cli_bench_run_bad_repo_root() -> None:
    code = main(
        [
            "bench-run",
            "--agent",
            "codex",
            "--task",
            "repo-index-report",
            "--repo-root",
            "/nonexistent-pmc-bench-root",
        ]
    )
    assert code == 2


def test_cli_bench_run_unknown_task_fails_cleanly(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("attestline.cli.agent_available", lambda _a: True)
    code = main(
        [
            "bench-run",
            "--agent",
            "codex",
            "--task",
            "bogus-task",
            "--repo-root",
            ".",
        ]
    )
    assert code == 2


def test_cli_bench_run_requires_task_or_all() -> None:
    code = main(["bench-run", "--agent", "codex", "--repo-root", "."])
    assert code == 2


def test_transcript_json_roundtrip(tmp_path: Path) -> None:
    t = _parse_codex_events(CODEX_STREAM, agent="Codex CLI", task_id="repo-index-report")
    out = tmp_path / "t.json"
    out.write_text(t.model_dump_json())
    payload = json.loads(out.read_text())
    assert payload["agent"] == "Codex CLI"
    assert payload["task_id"] == "repo-index-report"
    assert len(payload["calls"]) == 2


def test_submit_agent_score_posts_and_parses(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    captured: dict[str, Any] = {}

    def fake_urlopen(req: urllib.request.Request, timeout: int = 0) -> io.BytesIO:
        captured["url"] = req.full_url
        captured["token"] = req.get_header("X-attestline-token")
        data = req.data
        assert isinstance(data, bytes)
        captured["body"] = json.loads(data.decode())
        return io.BytesIO(
            json.dumps(
                {
                    "task_id": "repo-index-report",
                    "ground_truth": {"expected_tokens": ["1"]},
                    "scores": [
                        {
                            "task_id": "repo-index-report",
                            "agent": "Codex CLI",
                            "score": 100,
                            "tool_coverage": 1.0,
                            "call_validity": 1.0,
                            "verdict_match": 1.0,
                            "efficiency": 1.0,
                            "notes": [],
                        }
                    ],
                    "ranking": ["Codex CLI"],
                }
            ).encode()
        )

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)

    transcript = AgentTranscript(
        agent="Codex CLI",
        task_id="repo-index-report",
        calls=[],
        final_answer="done",
    )
    report = submit_agent_score(
        "http://bench.local/",
        "org-key-123",
        task_id="repo-index-report",
        repo_root=tmp_path,
        transcript=transcript,
        diff_text="diff --git a/x b/x",
    )
    assert captured["url"] == "http://bench.local/v1/bench/agents/score"
    assert captured["token"] == "org-key-123"
    body = captured["body"]
    assert isinstance(body, dict)
    assert body["task_id"] == "repo-index-report"
    assert body["diff_text"] == "diff --git a/x b/x"
    transcripts = body["transcripts"]
    assert isinstance(transcripts, list)
    first = transcripts[0]
    assert isinstance(first, dict)
    assert first["agent"] == "Codex CLI"
    assert report.scores[0].score == 100
    assert report.ranking == ["Codex CLI"]


def test_submit_agent_score_http_error(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    def fake_urlopen(req: urllib.request.Request, timeout: int = 0) -> object:
        raise urllib.error.HTTPError(
            url="http://x",
            code=401,
            msg="unauthorized",
            hdrs=email.message.Message(),
            fp=None,
        )

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    transcript = AgentTranscript(agent="a", task_id="t", calls=[], final_answer="")
    with pytest.raises(RuntimeError, match="HTTP 401"):
        submit_agent_score(
            "http://x",
            "bad",
            task_id="repo-index-report",
            repo_root=tmp_path,
            transcript=transcript,
        )


def test_fetch_agent_leaderboard_gets_and_parses(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, Any] = {}

    def fake_urlopen(req: urllib.request.Request, timeout: int = 0) -> io.BytesIO:
        captured["url"] = req.full_url
        captured["token"] = req.get_header("X-attestline-token")
        captured["method"] = req.get_method()
        return io.BytesIO(
            json.dumps(
                {
                    "configured": True,
                    "rows": [
                        {
                            "agent": "codex",
                            "tasks_covered": 8,
                            "mean_score": 65.0,
                            "best_task": "edge-case-checklist",
                            "worst_task": "ticket-sync-audit",
                            "total_runs": 8,
                        }
                    ],
                    "note": "test",
                }
            ).encode()
        )

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    board = fetch_agent_leaderboard("http://bench.local/", "org-key-9", limit=50)
    assert captured["url"] == ("http://bench.local/v1/bench/agents/leaderboard?limit=50")
    assert captured["token"] == "org-key-9"
    assert captured["method"] == "GET"
    assert board.configured is True
    assert board.rows[0].agent == "codex"
    assert board.rows[0].mean_score == 65.0


def test_fetch_agent_leaderboard_http_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fake_urlopen(req: urllib.request.Request, timeout: int = 0) -> object:
        raise urllib.error.HTTPError(
            url="http://x",
            code=503,
            msg="unavailable",
            hdrs=email.message.Message(),
            fp=None,
        )

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    with pytest.raises(RuntimeError, match="HTTP 503"):
        fetch_agent_leaderboard("http://x", "tok")


def test_bench_leaderboard_cli_requires_token(
    capsys: pytest.CaptureFixture[str],
) -> None:
    rc = main(["bench-leaderboard", "--api-token", ""])
    assert rc == 2
    assert "ATTESTLINE_API_TOKEN" in capsys.readouterr().err


def test_bench_run_runs_requires_all_tasks(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    import attestline.cli as cli_mod

    monkeypatch.setattr(cli_mod, "agent_available", lambda _a: True)
    rc = main(
        [
            "bench-run",
            "--agent",
            "codex",
            "--task",
            "repo-index-report",
            "--repo-root",
            str(tmp_path),
            "--runs",
            "3",
        ]
    )
    assert rc == 2
    assert "--all-tasks" in capsys.readouterr().err


def test_bench_run_runs_must_be_positive(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    import attestline.cli as cli_mod

    monkeypatch.setattr(cli_mod, "agent_available", lambda _a: True)
    rc = main(
        [
            "bench-run",
            "--agent",
            "codex",
            "--all-tasks",
            "--repo-root",
            str(tmp_path),
            "--runs",
            "0",
        ]
    )
    assert rc == 2
    assert ">= 1" in capsys.readouterr().err


def test_bench_doctor_reports_not_installed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import attestline.bench_runner as runner_mod

    monkeypatch.setattr(shutil, "which", lambda _b: None)
    checks = runner_mod.check_bench_agents(agent_id="codex")
    assert len(checks) == 1
    assert checks[0]["status"] == "not-installed"
    assert checks[0]["installed"] is False
    assert checks[0]["probed"] is False


def test_bench_doctor_codex_auth_signal(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import attestline.bench_runner as runner_mod

    monkeypatch.setattr(shutil, "which", lambda _b: "/usr/local/bin/codex")

    def fake_run(argv: list[str], **kwargs: Any) -> Any:
        assert argv == ["codex", "login", "status"]
        proc = type("Proc", (), {})()
        proc.returncode = 0
        proc.stdout = "Logged in using ChatGPT\n"
        proc.stderr = ""
        return proc

    monkeypatch.setattr(subprocess, "run", fake_run)
    checks = runner_mod.check_bench_agents(agent_id="codex")
    assert checks[0]["status"] == "ready"
    assert "Logged in" in checks[0]["detail"]


def test_bench_doctor_env_key_satisfies_auth(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import attestline.bench_runner as runner_mod

    monkeypatch.setattr(shutil, "which", lambda _b: "/usr/local/bin/claude")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    checks = runner_mod.check_bench_agents(agent_id="claude")
    assert checks[0]["status"] == "ready"
    assert "ANTHROPIC_API_KEY" in checks[0]["detail"]


def test_bench_doctor_probe_failure_marks_needs_auth(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import attestline.bench_runner as runner_mod

    monkeypatch.setattr(shutil, "which", lambda _b: "/usr/local/bin/claude")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)

    def fake_run(argv: list[str], **kwargs: Any) -> Any:
        proc = type("Proc", (), {})()
        proc.returncode = 1
        proc.stdout = ""
        proc.stderr = "Failed to authenticate: OAuth session expired"
        return proc

    monkeypatch.setattr(subprocess, "run", fake_run)
    checks = runner_mod.check_bench_agents(agent_id="claude", probe=True)
    assert checks[0]["probed"] is True
    assert checks[0]["status"] == "needs-auth"
    assert "OAuth session expired" in checks[0]["detail"]


def test_bench_doctor_probe_success_marks_ready(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import attestline.bench_runner as runner_mod

    monkeypatch.setattr(shutil, "which", lambda _b: "/usr/local/bin/claude")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)

    def fake_run(argv: list[str], **kwargs: Any) -> Any:
        proc = type("Proc", (), {})()
        proc.returncode = 0
        proc.stdout = "ok"
        proc.stderr = ""
        return proc

    monkeypatch.setattr(subprocess, "run", fake_run)
    checks = runner_mod.check_bench_agents(agent_id="claude", probe=True)
    assert checks[0]["status"] == "ready"
    assert "probe ok" in checks[0]["detail"]


def test_bench_doctor_probe_rc0_auth_output_marks_needs_auth(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Goose exits 0 on 'No provider configured' — output, not rc, decides."""
    import attestline.bench_runner as runner_mod

    monkeypatch.setattr(shutil, "which", lambda _b: "/usr/local/bin/goose")

    def fake_run(argv: list[str], **kwargs: Any) -> Any:
        proc = type("Proc", (), {})()
        proc.returncode = 0
        proc.stdout = "error: No provider configured. Run 'goose configure' first."
        proc.stderr = ""
        return proc

    monkeypatch.setattr(subprocess, "run", fake_run)
    checks = runner_mod.check_bench_agents(agent_id="goose", probe=True)
    assert checks[0]["probed"] is True
    assert checks[0]["status"] == "needs-auth"
    assert "goose configure" in checks[0]["fix"]


def test_bench_doctor_cli_all_agents(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(shutil, "which", lambda _b: None)
    rc = main(["bench-doctor"])
    out = capsys.readouterr().out
    assert rc == 0
    for agent in ("codex", "claude", "cursor-agent", "gemini", "goose"):
        assert agent in out
    assert "not-installed" in out


def test_bench_doctor_cli_json(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(shutil, "which", lambda _b: None)
    rc = main(["bench-doctor", "--agent", "codex", "--json"])
    payload = json.loads(capsys.readouterr().out)
    assert rc == 0
    assert payload[0]["agent"] == "codex"
    assert payload[0]["status"] == "not-installed"


def test_transcript_is_auth_failure_detects_oauth_error() -> None:
    from attestline.bench_runner import transcript_is_auth_failure

    t = AgentTranscript(
        agent="Claude Code",
        task_id="repo-index-report",
        calls=[],
        final_answer="Failed to authenticate: OAuth session expired",
    )
    assert transcript_is_auth_failure(t) is True


def test_transcript_is_auth_failure_ignores_real_attempts() -> None:
    from attestline.bench_runner import transcript_is_auth_failure

    # Zero calls but a normal answer — bad run, not auth.
    t_empty = AgentTranscript(
        agent="Codex", task_id="repo-index-report", calls=[], final_answer="done"
    )
    assert transcript_is_auth_failure(t_empty) is False
    # Auth-looking final answer but the agent did call tools — real attempt.
    t_calls = AgentTranscript(
        agent="Codex",
        task_id="repo-index-report",
        calls=[AgentToolCallRecord(tool="attestline_index", arguments={}, is_error=False)],
        final_answer="oauth mention in output",
    )
    assert transcript_is_auth_failure(t_calls) is False


def test_bench_run_marks_auth_failure_and_skips_submit(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    import attestline.cli as cli_mod

    fake = AgentTranscript(
        agent="Claude Code",
        task_id="repo-index-report",
        calls=[],
        final_answer="Failed to authenticate: OAuth session expired",
    )
    monkeypatch.setattr(cli_mod, "agent_available", lambda _a: True)
    monkeypatch.setattr(cli_mod, "run_external_agent", lambda *a, **kw: fake)
    submitted: list[bool] = []

    def _boom(*_a: Any, **_kw: Any) -> Any:
        submitted.append(True)
        raise RuntimeError("should not submit")

    monkeypatch.setattr(cli_mod, "submit_agent_score", _boom)
    rc = main(
        [
            "bench-run",
            "--agent",
            "claude",
            "--all-tasks",
            "--repo-root",
            str(tmp_path),
            "--submit",
            "--api-token",
            "tok",
        ]
    )
    err = capsys.readouterr().err
    assert rc == 1
    assert "AUTH FAILURE" in err
    assert "bench-doctor" in err
    assert submitted == []


def test_run_external_agent_surfaces_stdout_residue(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Goose reports 'No provider configured' as plain stdout text (rc 1) —
    the transcript must surface it so the auth guard can flag the run."""
    import attestline.bench_runner as runner_mod
    from attestline.bench_runner import transcript_is_auth_failure

    monkeypatch.setattr(shutil, "which", lambda _b: "/usr/local/bin/goose")

    def fake_run(argv: list[str], **kwargs: Any) -> Any:
        assert argv[:4] == ["goose", "run", "--no-profile", "--no-session"]
        assert "--with-extension" in argv
        proc = type("Proc", (), {})()
        proc.returncode = 1
        proc.stdout = "  error: No provider configured. Run 'goose configure' first."
        proc.stderr = ""
        return proc

    monkeypatch.setattr(subprocess, "run", fake_run)
    transcript = runner_mod.run_external_agent("goose", "repo-index-report", repo_root=tmp_path)
    assert transcript.calls == []
    assert "No provider configured" in transcript.final_answer
    assert transcript_is_auth_failure(transcript) is True
