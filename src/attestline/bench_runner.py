"""Drive external agent CLIs against Attestline agent-benchmark tasks.

Runs a real third-party coding agent (Codex, Claude Code, …) non-interactively
with the Attestline MCP server attached, captures its tool calls and final
answer as an :class:`AgentTranscript`, and optionally scores it locally
against recomputed ground truth.

This is the live counterpart of the transcript-submission API: instead of a
human pasting recorded JSON, the CLI produces the transcript itself.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from attestline.agent_bench import (
    compute_ground_truth,
    get_bench_task,
    score_agent_runs,
)
from attestline.indexer import index_repository
from attestline.models import (
    AgentBenchReport,
    AgentLeaderboardResponse,
    AgentToolCallRecord,
    AgentTranscript,
    RepoMap,
)
from attestline.tickets import TicketProvider

_MCP_SERVER_NAME = "attestline"


@dataclass(frozen=True)
class BenchAgentSpec:
    """How to launch and parse one external agent CLI."""

    id: str
    label: str
    binary: str


BENCH_AGENTS: dict[str, BenchAgentSpec] = {
    "codex": BenchAgentSpec(id="codex", label="Codex CLI", binary="codex"),
    "claude": BenchAgentSpec(id="claude", label="Claude Code", binary="claude"),
    "cursor-agent": BenchAgentSpec(id="cursor-agent", label="Cursor Agent", binary="cursor-agent"),
    "gemini": BenchAgentSpec(id="gemini", label="Gemini CLI", binary="gemini"),
    "goose": BenchAgentSpec(id="goose", label="Goose", binary="goose"),
}


def bench_agent_ids() -> list[str]:
    """Supported external-agent ids for the bench-run CLI."""
    return sorted(BENCH_AGENTS)


def agent_available(agent_id: str) -> bool:
    spec = BENCH_AGENTS.get(agent_id)
    return spec is not None and shutil.which(spec.binary) is not None


def _mcp_server_argv() -> list[str]:
    """Command that launches the Attestline stdio MCP server."""
    return [sys.executable, "-m", "attestline.cli", "mcp"]


def build_task_prompt(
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
    attestline_tools: bool = True,
) -> str:
    """Render the benchmark task prompt with concrete input values."""
    task = get_bench_task(task_id)
    if task is None:
        raise ValueError(f"Unknown benchmark task: {task_id}")
    tool_line = (
        "Use the Attestline MCP tools (server 'attestline') for every lookup; "
        "do not inspect the repository with other tools."
        if attestline_tools
        else "Inspect the repository directly with your own file and shell "
        "tools; do not use MCP tools."
    )
    lines = [
        task.prompt,
        "",
        tool_line,
        f"repo_root = {repo_root.resolve()}",
    ]
    if prd_markdown:
        lines += [
            f"prd_path = {prd_path}",
            "prd_markdown =",
            "```markdown",
            prd_markdown,
            "```",
        ]
    if ticket_id or ticket_title or ticket_description:
        lines += [
            f"ticket_id = {ticket_id}",
            f"ticket_title = {ticket_title}",
            f"ticket_description = {ticket_description}",
            f"provider = {provider}",
        ]
    if diff_text:
        lines += ["diff_text =", "```diff", diff_text, "```"]
    if telemetry_events:
        lines += [
            "telemetry_events =",
            "```json",
            json.dumps(telemetry_events, indent=2),
            "```",
        ]
    lines += [
        "",
        (
            "Finish with a concise final answer containing the requested "
            "figures verbatim (counts, statuses, scores)."
        ),
    ]
    return "\n".join(lines)


def _codex_command(
    prompt: str,
    *,
    workdir: Path,
    manual: bool = False,
) -> list[str]:
    argv = [
        "codex",
        "exec",
        "--json",
        "--skip-git-repo-check",
        "--ephemeral",
        "--ignore-user-config",
    ]
    if not manual:
        mcp = _mcp_server_argv()
        argv += [
            "-c",
            f"mcp_servers.{_MCP_SERVER_NAME}.command={json.dumps(mcp[0])}",
            "-c",
            f"mcp_servers.{_MCP_SERVER_NAME}.args={json.dumps(mcp[1:])}",
        ]
    argv += [
        "--dangerously-bypass-approvals-and-sandbox",
        "-C",
        str(workdir),
        prompt,
    ]
    return argv


def _claude_command(
    prompt: str,
    *,
    workdir: Path,
    repo_root: Path,
    mcp_config_path: Path | None = None,
) -> list[str]:
    argv = [
        "claude",
        "-p",
        prompt,
        "--output-format",
        "stream-json",
        "--verbose",
    ]
    if mcp_config_path is not None:
        argv += [
            "--mcp-config",
            str(mcp_config_path),
            "--strict-mcp-config",
        ]
    argv += [
        "--permission-mode",
        "bypassPermissions",
        "--add-dir",
        str(repo_root.resolve()),
    ]
    return argv


def _write_claude_mcp_config(path: Path) -> None:
    argv = _mcp_server_argv()
    path.write_text(
        json.dumps(
            {
                "mcpServers": {
                    _MCP_SERVER_NAME: {
                        "command": argv[0],
                        "args": argv[1:],
                    }
                }
            }
        )
    )


def _write_cursor_mcp_config(workdir: Path) -> Path:
    """Project-level Cursor MCP config: ``<workdir>/.cursor/mcp.json``."""
    argv = _mcp_server_argv()
    cfg_dir = workdir / ".cursor"
    cfg_dir.mkdir(parents=True, exist_ok=True)
    path = cfg_dir / "mcp.json"
    path.write_text(
        json.dumps(
            {
                "mcpServers": {
                    _MCP_SERVER_NAME: {
                        "command": argv[0],
                        "args": argv[1:],
                    }
                }
            }
        )
    )
    return path


def _write_gemini_mcp_config(workdir: Path) -> Path:
    """Project-level Gemini MCP config: ``<workdir>/.gemini/settings.json``."""
    argv = _mcp_server_argv()
    cfg_dir = workdir / ".gemini"
    cfg_dir.mkdir(parents=True, exist_ok=True)
    path = cfg_dir / "settings.json"
    path.write_text(
        json.dumps(
            {
                "mcpServers": {
                    _MCP_SERVER_NAME: {
                        "command": argv[0],
                        "args": argv[1:],
                    }
                }
            }
        )
    )
    return path


def _cursor_command(prompt: str, *, workdir: Path, manual: bool = False) -> list[str]:
    argv = [
        "cursor-agent",
        "-p",
        prompt,
        "--output-format",
        "stream-json",
    ]
    if not manual:
        argv.append("--approve-mcps")
    argv += [
        "--trust",
        "--workspace",
        str(workdir),
    ]
    return argv


def _gemini_command(prompt: str) -> list[str]:
    return [
        "gemini",
        "-p",
        prompt,
        "-o",
        "stream-json",
        "--yolo",
        "--skip-trust",
    ]


def _goose_command(prompt: str, *, manual: bool = False) -> list[str]:
    """Goose: the Attestline MCP server attaches as an inline stdio extension.

    ``--no-profile`` drops the user's default extensions/config so the run
    only sees the attestline server; ``--no-session`` keeps it stateless.
    Manual arm omits the extension entirely — the agent answers with its
    built-in file/shell tools only.
    """
    argv = [
        "goose",
        "run",
        "--no-profile",
        "--no-session",
    ]
    if not manual:
        argv += [
            "--with-extension",
            " ".join(_mcp_server_argv()),
        ]
    argv += [
        "--output-format",
        "stream-json",
        "-t",
        prompt,
    ]
    return argv


def _strip_mcp_prefix(tool: str) -> str:
    prefix = f"mcp__{_MCP_SERVER_NAME}__"
    return tool.removeprefix(prefix)


def _parse_codex_events(text: str, *, agent: str, task_id: str) -> AgentTranscript:
    calls_by_id: dict[str, AgentToolCallRecord] = {}
    call_order: list[str] = []
    final_answer = ""
    for line in text.splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(event, dict) or event.get("type") != "item.completed":
            continue
        item = event.get("item")
        if not isinstance(item, dict):
            continue
        if item.get("type") == "mcp_tool_call":
            item_id = str(item.get("id") or len(call_order))
            arguments = item.get("arguments")
            record = AgentToolCallRecord(
                tool=_strip_mcp_prefix(str(item.get("tool") or "")),
                is_error=item.get("error") is not None
                or item.get("status") not in (None, "completed"),
                arguments=arguments if isinstance(arguments, dict) else {},
            )
            # item.completed may repeat per status transition; the latest
            # wins, order is fixed by first sighting.
            if item_id not in calls_by_id:
                call_order.append(item_id)
            calls_by_id[item_id] = record
        elif item.get("type") == "agent_message":
            text_value = item.get("text")
            if isinstance(text_value, str):
                final_answer = text_value
    calls = [calls_by_id[cid] for cid in call_order if cid in calls_by_id]
    return AgentTranscript(
        agent=agent,
        task_id=task_id,
        calls=calls,
        final_answer=final_answer,
    )


def _parse_claude_events(text: str, *, agent: str, task_id: str) -> AgentTranscript:
    # tool_use blocks carry ids; tool_result blocks reference them via
    # tool_use_id, so errors can be correlated exactly.
    pending: dict[str, tuple[str, dict[str, Any]]] = {}
    call_order: list[str] = []
    errored_ids: set[str] = set()
    final_answer = ""
    cost_usd: float | None = None
    latency_ms: int | None = None
    for line in text.splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(event, dict):
            continue
        etype = event.get("type")
        if etype == "assistant":
            message = event.get("message")
            content = message.get("content") if isinstance(message, dict) else None
            if isinstance(content, list):
                for block in content:
                    if isinstance(block, dict) and block.get("type") == "tool_use":
                        name = str(block.get("name") or "")
                        if not name.startswith("mcp__"):
                            continue
                        tool_input = block.get("input")
                        call_id = str(block.get("id") or name)
                        pending[call_id] = (
                            _strip_mcp_prefix(name),
                            tool_input if isinstance(tool_input, dict) else {},
                        )
                        call_order.append(call_id)
        elif etype == "user":
            message = event.get("message")
            content = message.get("content") if isinstance(message, dict) else None
            if isinstance(content, list):
                for block in content:
                    if (
                        isinstance(block, dict)
                        and block.get("type") == "tool_result"
                        and block.get("is_error") is True
                    ):
                        errored_ids.add(str(block.get("tool_use_id") or ""))
        elif etype == "result":
            result_text = event.get("result")
            if isinstance(result_text, str):
                final_answer = result_text
            raw_cost = event.get("total_cost_usd")
            if isinstance(raw_cost, (int, float)):
                cost_usd = float(raw_cost)
            raw_ms = event.get("duration_ms")
            if isinstance(raw_ms, (int, float)):
                latency_ms = int(raw_ms)
    calls = [
        AgentToolCallRecord(
            tool=pending[cid][0],
            is_error=cid in errored_ids,
            arguments=pending[cid][1],
        )
        for cid in call_order
        if cid in pending
    ]
    return AgentTranscript(
        agent=agent,
        task_id=task_id,
        calls=calls,
        final_answer=final_answer,
        latency_ms=latency_ms,
        cost_usd=cost_usd,
    )


def _agent_tool_name(raw: str) -> str | None:
    """Extract the ``attestline_*`` tool name from an agent-specific alias.

    Agents prefix MCP tools differently (``attestline_attestline_index``,
    ``mcp_attestline_attestline_drift``); the real tool name is the segment
    after the last ``attestline_`` marker.
    """
    if "attestline_" not in raw:
        return None
    tail = raw.rsplit("attestline_", 1)[-1]
    return f"attestline_{tail}" if tail else None


def _parse_cursor_events(text: str, *, agent: str, task_id: str) -> AgentTranscript:
    """Parse cursor-agent ``--output-format stream-json`` output.

    The stream mirrors Claude Code's shape (assistant ``tool_use`` blocks,
    user ``tool_result`` blocks, a terminal ``result`` event) but MCP tool
    names arrive prefixed differently, so names are normalized by regex.
    """
    pending: dict[str, tuple[str, dict[str, Any]]] = {}
    call_order: list[str] = []
    errored_ids: set[str] = set()
    final_answer = ""
    latency_ms: int | None = None
    for line in text.splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(event, dict):
            continue
        etype = event.get("type")
        if etype == "assistant":
            message = event.get("message")
            content = message.get("content") if isinstance(message, dict) else None
            if isinstance(content, list):
                for block in content:
                    if isinstance(block, dict) and block.get("type") == "tool_use":
                        tool = _agent_tool_name(str(block.get("name") or ""))
                        if tool is None:
                            continue
                        tool_input = block.get("input")
                        call_id = str(block.get("id") or tool)
                        pending[call_id] = (
                            tool,
                            tool_input if isinstance(tool_input, dict) else {},
                        )
                        call_order.append(call_id)
        elif etype == "user":
            message = event.get("message")
            content = message.get("content") if isinstance(message, dict) else None
            if isinstance(content, list):
                for block in content:
                    if (
                        isinstance(block, dict)
                        and block.get("type") == "tool_result"
                        and block.get("is_error") is True
                    ):
                        errored_ids.add(str(block.get("tool_use_id") or ""))
        elif etype == "result":
            result_text = event.get("result")
            if isinstance(result_text, str):
                final_answer = result_text
            raw_ms = event.get("duration_ms")
            if isinstance(raw_ms, (int, float)):
                latency_ms = int(raw_ms)
    calls = [
        AgentToolCallRecord(
            tool=pending[cid][0],
            is_error=cid in errored_ids,
            arguments=pending[cid][1],
        )
        for cid in call_order
        if cid in pending
    ]
    return AgentTranscript(
        agent=agent,
        task_id=task_id,
        calls=calls,
        final_answer=final_answer,
        latency_ms=latency_ms,
    )


def _parse_gemini_events(text: str, *, agent: str, task_id: str) -> AgentTranscript:
    """Parse ``gemini -o stream-json`` output.

    Gemini emits typed events (``tool_use``/``tool_result``/``message``/
    ``result``); tool results carry no call ids, so errors are paired with
    tool calls in stream order.
    """
    raw_calls: list[tuple[str, dict[str, Any]]] = []
    result_statuses: list[bool] = []
    assistant_text: list[str] = []
    final_answer = ""
    for line in text.splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(event, dict):
            continue
        etype = event.get("type")
        if etype == "tool_use":
            tool = _agent_tool_name(str(event.get("tool_name") or event.get("name") or ""))
            if tool is None:
                continue
            params = event.get("parameters") or event.get("input")
            raw_calls.append(
                (
                    tool,
                    params if isinstance(params, dict) else {},
                )
            )
        elif etype == "tool_result":
            status = str(event.get("status") or "").lower()
            result_statuses.append(status in {"error", "failed"})
        elif etype == "message":
            if event.get("role") == "assistant":
                content = event.get("content")
                if isinstance(content, str):
                    assistant_text.append(content)
        elif etype == "result":
            response = event.get("response") or event.get("result")
            if isinstance(response, str):
                final_answer = response
    calls = [
        AgentToolCallRecord(
            tool=tool,
            is_error=result_statuses[i] if i < len(result_statuses) else False,
            arguments=args,
        )
        for i, (tool, args) in enumerate(raw_calls)
    ]
    if not final_answer and assistant_text:
        final_answer = assistant_text[-1]
    return AgentTranscript(
        agent=agent,
        task_id=task_id,
        calls=calls,
        final_answer=final_answer,
    )


def _parse_goose_events(text: str, *, agent: str, task_id: str) -> AgentTranscript:
    """Parse ``goose run --output-format stream-json`` output.

    Goose emits ``{"type": "message"|"notification"|"error"|"complete"}``
    frames (``StreamEvent`` in goose-cli). ``message`` frames carry camelCase
    content blocks — ``toolRequest``/``toolResponse``/``text`` — and the same
    message re-emits as it streams, so tool calls are deduped by request id.
    ``toolCall``/``toolResult`` are ``{"status": "success"|"error", ...}``.
    """
    pending: dict[str, tuple[str, dict[str, Any]]] = {}
    call_order: list[str] = []
    errored_ids: set[str] = set()
    last_text: list[str] = []
    stream_errors: list[str] = []
    cost_usd: float | None = None
    for line in text.splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(event, dict):
            continue
        etype = event.get("type")
        if etype == "message":
            message = event.get("message")
            content = message.get("content") if isinstance(message, dict) else None
            if not isinstance(content, list):
                continue
            texts: list[str] = []
            for block in content:
                if not isinstance(block, dict):
                    continue
                btype = block.get("type")
                if btype == "toolRequest":
                    call = block.get("toolCall")
                    if not isinstance(call, dict) or call.get("status") == "error":
                        continue
                    value = call.get("value")
                    if not isinstance(value, dict):
                        continue
                    tool = _agent_tool_name(str(value.get("name") or ""))
                    if tool is None:
                        continue
                    call_id = str(block.get("id") or tool)
                    if call_id not in pending:
                        call_order.append(call_id)
                    args = value.get("arguments")
                    pending[call_id] = (tool, args if isinstance(args, dict) else {})
                elif btype == "toolResponse":
                    result = block.get("toolResult")
                    if isinstance(result, dict) and result.get("status") == "error":
                        errored_ids.add(str(block.get("id") or ""))
                elif btype == "text":
                    block_text = block.get("text")
                    if isinstance(block_text, str) and block_text.strip():
                        texts.append(block_text)
            if texts and isinstance(message, dict) and message.get("role") == "assistant":
                last_text = texts
        elif etype == "error":
            err = event.get("error")
            if isinstance(err, str) and err.strip():
                stream_errors.append(err.strip())
        elif etype == "complete":
            raw_cost = event.get("cost_usd")
            if isinstance(raw_cost, (int, float)):
                cost_usd = float(raw_cost)
    calls = [
        AgentToolCallRecord(
            tool=pending[cid][0],
            is_error=cid in errored_ids,
            arguments=pending[cid][1],
        )
        for cid in call_order
        if cid in pending
    ]
    final_answer = "\n".join(last_text).strip()
    if not final_answer and stream_errors:
        final_answer = stream_errors[-1]
    return AgentTranscript(
        agent=agent,
        task_id=task_id,
        calls=calls,
        final_answer=final_answer,
        cost_usd=cost_usd,
    )


def run_external_agent(
    agent_id: str,
    task_id: str,
    *,
    repo_root: Path,
    workdir: Path | None = None,
    timeout: int = 600,
    prd_markdown: str = "",
    prd_path: str = "PRD.md",
    ticket_id: str = "",
    ticket_title: str = "",
    ticket_description: str = "",
    provider: TicketProvider = "linear",
    diff_text: str = "",
    telemetry_events: list[dict[str, Any]] | None = None,
    manual: bool = False,
) -> AgentTranscript:
    """Run an external agent CLI on a benchmark task and capture its transcript.

    ``manual=True`` runs the comparative baseline arm: the same task and
    agent, but with no Attestline MCP tools wired in — the agent answers
    with its native file/shell tools.
    """
    spec = BENCH_AGENTS.get(agent_id)
    if spec is None:
        raise ValueError(f"Unknown agent '{agent_id}'. Supported: {', '.join(bench_agent_ids())}")
    if not agent_available(agent_id):
        raise ValueError(f"Agent CLI '{spec.binary}' is not on PATH")
    get_bench_task(task_id)  # validates task_id

    prompt = build_task_prompt(
        task_id,
        repo_root=repo_root,
        prd_markdown=prd_markdown,
        prd_path=prd_path,
        ticket_id=ticket_id,
        ticket_title=ticket_title,
        ticket_description=ticket_description,
        provider=provider,
        diff_text=diff_text,
        telemetry_events=telemetry_events,
        attestline_tools=not manual,
    )

    started = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="attestline-bench-") as tmp:
        tmp_path = Path(tmp)
        cwd = workdir if workdir is not None else tmp_path
        cwd.mkdir(parents=True, exist_ok=True)
        if agent_id == "codex":
            argv = _codex_command(prompt, workdir=cwd, manual=manual)
        elif agent_id == "claude":
            mcp_config = tmp_path / "mcp.json" if not manual else None
            if mcp_config is not None:
                _write_claude_mcp_config(mcp_config)
            argv = _claude_command(
                prompt, workdir=cwd, repo_root=repo_root, mcp_config_path=mcp_config
            )
        elif agent_id == "cursor-agent":
            if not manual:
                _write_cursor_mcp_config(cwd)
            argv = _cursor_command(prompt, workdir=cwd, manual=manual)
        elif agent_id == "goose":
            argv = _goose_command(prompt, manual=manual)
        else:
            if not manual:
                _write_gemini_mcp_config(cwd)
            argv = _gemini_command(prompt)
        proc = subprocess.run(  # noqa: S603 — argv is built from fixed parts
            argv,
            cwd=str(cwd),
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
            env=_subprocess_env(agent_id),
        )
    wall_ms = int((time.monotonic() - started) * 1000)
    if proc.returncode != 0 and not proc.stdout.strip():
        raise RuntimeError(_run_failure_message(spec, proc))

    parsers = {
        "codex": _parse_codex_events,
        "claude": _parse_claude_events,
        "cursor-agent": _parse_cursor_events,
        "gemini": _parse_gemini_events,
        "goose": _parse_goose_events,
    }
    agent_label = f"{spec.label} (manual)" if manual else spec.label
    transcript = parsers[agent_id](proc.stdout, agent=agent_label, task_id=task_id)
    # When no events parse into calls/answer, the real failure lives in
    # whatever the CLI printed — verified: goose emits "No provider
    # configured" as plain stdout text. Surface it as the answer so the
    # transcript auth guard can fire instead of recording an empty run.
    if not transcript.calls and not transcript.final_answer.strip():
        residue = proc.stderr.strip() or proc.stdout.strip()
        if residue:
            transcript = transcript.model_copy(update={"final_answer": residue[:500]})
    if transcript.latency_ms is None:
        transcript = transcript.model_copy(update={"latency_ms": wall_ms})
    return transcript


_AUTH_ERROR_PATTERNS = (
    "authenticate",
    "authentication required",
    "not logged in",
    "logged out",
    "oauth",
    "api key",
    "api_key",
    "unauthorized",
    "credential",
    "ineligible",
    "credit balance",
    "provider configured",
)


def _looks_like_auth_error(stderr: str) -> bool:
    lowered = stderr.lower()
    return any(pat in lowered for pat in _AUTH_ERROR_PATTERNS)


def _run_failure_message(spec: BenchAgentSpec, proc: subprocess.CompletedProcess[str]) -> str:
    """Error for a failed agent run — classifies auth failures with a next step."""
    stderr = proc.stderr.strip()[:500] or "no stderr"
    msg = f"{spec.label} exited {proc.returncode}: {stderr}"
    if _looks_like_auth_error(stderr):
        msg += (
            f"\nHint: this looks like an auth failure — run "
            f"`attestline bench-doctor --agent {spec.id} --probe` to confirm, "
            f"then {agent_auth_fix(spec.id)}."
        )
    return msg


def agent_auth_fix(agent_id: str) -> str:
    """Remediation command/env for an agent's auth failure."""
    check = _AGENT_AUTH_CHECKS.get(agent_id)
    return check["fix"] if check else "re-authenticate the agent CLI"


def transcript_is_auth_failure(transcript: AgentTranscript) -> bool:
    """True when the transcript is really an auth failure, not a task attempt.

    Some agent CLIs exit 0 while emitting an auth error as the final answer
    (e.g. ``claude -p`` on an expired OAuth session) — zero tool calls plus an
    auth-pattern answer means the run never reached the task. Scoring or
    submitting that transcript would poison the leaderboard.
    """
    return not transcript.calls and _looks_like_auth_error(transcript.final_answer)


def score_transcript_locally(
    transcript: AgentTranscript,
    *,
    repo_root: Path,
    repo_map: RepoMap | None = None,
    prd_markdown: str = "",
    prd_path: str = "PRD.md",
    ticket_id: str = "",
    ticket_title: str = "",
    ticket_description: str = "",
    provider: TicketProvider = "linear",
    diff_text: str = "",
    telemetry_events: list[dict[str, Any]] | None = None,
) -> AgentBenchReport:
    """Score a transcript against ground truth recomputed from the local repo."""
    if repo_map is None:
        repo_map = index_repository(repo_root)
    truth = compute_ground_truth(
        transcript.task_id,
        repo_map=repo_map,
        repo_root=repo_root.resolve(),
        prd_markdown=prd_markdown,
        prd_path=prd_path,
        ticket_id=ticket_id,
        ticket_title=ticket_title,
        ticket_description=ticket_description,
        provider=provider,
        diff_text=diff_text,
        telemetry_events=telemetry_events,
    )
    return score_agent_runs(transcript.task_id, [transcript], truth)


def submit_agent_score(
    api_url: str,
    api_token: str,
    *,
    task_id: str,
    repo_root: Path,
    transcript: AgentTranscript,
    prd_markdown: str = "",
    prd_path: str = "PRD.md",
    ticket_id: str = "",
    ticket_title: str = "",
    ticket_description: str = "",
    provider: TicketProvider = "linear",
    diff_text: str = "",
    telemetry_events: list[dict[str, Any]] | None = None,
    timeout: int = 300,
) -> AgentBenchReport:
    """Submit a transcript to ``POST /v1/bench/agents/score``.

    The server recomputes ground truth itself, so ``repo_root`` must be
    visible to that Attestline instance (a ``attestline serve`` on the same
    machine/repo, or CI where the repo is checked out server-side).
    Successful submissions are recorded in the org's score history.
    """
    body = {
        "task_id": task_id,
        "repo_root": str(repo_root.resolve()),
        "prd_markdown": prd_markdown,
        "prd_path": prd_path,
        "ticket_id": ticket_id,
        "ticket_title": ticket_title,
        "ticket_description": ticket_description,
        "provider": provider,
        "diff_text": diff_text,
        "telemetry_events": telemetry_events or [],
        "transcripts": [transcript.model_dump(mode="json")],
    }
    request = urllib.request.Request(  # noqa: S310 — caller-supplied API base
        f"{api_url.rstrip('/')}/v1/bench/agents/score",
        data=json.dumps(body).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "X-Attestline-Token": api_token,
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as resp:  # noqa: S310
            payload = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:500]
        raise RuntimeError(f"score submission failed: HTTP {exc.code} {detail}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"score submission failed: {exc.reason}") from exc
    return AgentBenchReport.model_validate(payload)


def fetch_agent_leaderboard(
    api_url: str,
    api_token: str,
    *,
    limit: int = 200,
    timeout: int = 30,
) -> AgentLeaderboardResponse:
    """GET ``/v1/bench/agents/leaderboard`` from a Attestline API instance."""
    request = urllib.request.Request(  # noqa: S310 — caller-supplied API base
        f"{api_url.rstrip('/')}/v1/bench/agents/leaderboard?limit={limit}",
        headers={"X-Attestline-Token": api_token},
        method="GET",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as resp:  # noqa: S310
            payload = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:500]
        raise RuntimeError(f"leaderboard fetch failed: HTTP {exc.code} {detail}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"leaderboard fetch failed: {exc.reason}") from exc
    return AgentLeaderboardResponse.model_validate(payload)


# ---------------------------------------------------------------------------
# bench-doctor: adapter health checks
# ---------------------------------------------------------------------------

# Cheap auth signal per agent (no model call). ``argv`` runs a status command;
# ``env`` lists API-key env vars that also prove auth; ``fix`` is the remedy.
_AGENT_AUTH_CHECKS: dict[str, dict[str, Any]] = {
    "codex": {
        "argv": ["codex", "login", "status"],
        "env": [],
        "fix": "codex login",
    },
    "claude": {
        "argv": [],
        "env": ["ANTHROPIC_API_KEY"],
        "fix": "run `claude` and type /login (or set ANTHROPIC_API_KEY)",
    },
    "cursor-agent": {
        "argv": [],
        "env": ["CURSOR_API_KEY"],
        "fix": "run `agent login` (or set CURSOR_API_KEY)",
    },
    "gemini": {
        "argv": [],
        "env": ["GEMINI_API_KEY", "GOOGLE_API_KEY"],
        "fix": "set GEMINI_API_KEY (AI Studio key — Code Assist OAuth is retired)",
    },
    "goose": {
        "argv": [],
        "env": [],
        "fix": (
            "run `goose configure` (provider + key — or set GOOSE_PROVIDER and "
            "the provider's API key env); free local path: `ollama pull "
            "llama3.1:8b` then GOOSE_PROVIDER=ollama GOOSE_MODEL=llama3.1:8b "
            "(non-reasoning tool models are far faster — thinking models stall)"
        ),
    },
}

_PROBE_PROMPT = "Reply with exactly: ok"


def _subprocess_env(agent_id: str) -> dict[str, str]:
    """Environment for agent CLI subprocesses (run + probe paths).

    Ollama listens IPv4-only; on macOS goose's default ``localhost`` resolves
    to ``::1`` and every call fails with "could not connect to ollama". When
    the user selects the ollama provider, pin ``OLLAMA_HOST`` to the IPv4
    address unless they already set it.
    """
    env = dict(os.environ)
    if agent_id == "goose" and env.get("GOOSE_PROVIDER", "").strip().lower() == "ollama":
        env.setdefault("OLLAMA_HOST", "http://127.0.0.1:11434")
    return env


def _probe_argv(agent_id: str, workdir: Path) -> list[str]:
    """Minimal non-interactive prompt per agent — no MCP, no repo needed."""
    if agent_id == "codex":
        return [
            "codex",
            "exec",
            "--skip-git-repo-check",
            "--ephemeral",
            "--ignore-user-config",
            "-C",
            str(workdir),
            _PROBE_PROMPT,
        ]
    if agent_id == "claude":
        return ["claude", "-p", _PROBE_PROMPT]
    if agent_id == "cursor-agent":
        return ["cursor-agent", "-p", _PROBE_PROMPT]
    if agent_id == "gemini":
        return ["gemini", "-p", _PROBE_PROMPT]
    if agent_id == "goose":
        return ["goose", "run", "--no-profile", "--no-session", "-t", _PROBE_PROMPT]
    raise ValueError(f"unknown bench agent: {agent_id}")


def _run_quiet(
    argv: list[str],
    *,
    timeout: int,
    cwd: Path | None = None,
    env: dict[str, str] | None = None,
) -> tuple[int, str]:
    """Run a check/probe command; return (returncode, combined output snippet)."""
    try:
        proc = subprocess.run(  # noqa: S603 — argv built from fixed agent specs
            argv,
            check=False,
            capture_output=True,
            text=True,
            timeout=timeout,
            cwd=cwd,
            env=env,
        )
    except FileNotFoundError:
        return 127, ""
    except subprocess.TimeoutExpired:
        return 124, f"timed out after {timeout}s"
    out = (proc.stdout or "") + (proc.stderr or "")
    return proc.returncode, out.strip()


def _auth_signal(agent_id: str, *, timeout: int) -> tuple[str, str]:
    """Cheap auth check that never calls a model.

    Returns (status, detail): 'ready' when a status command or env key proves
    auth, 'unchecked' when only a live probe can tell, 'needs-auth' when a
    status command explicitly reports logged-out.
    """
    check = _AGENT_AUTH_CHECKS[agent_id]
    if any(os.environ.get(name) for name in check["env"]):
        return "ready", f"API key env set ({check['env'][0]})"
    if check["argv"]:
        rc, out = _run_quiet(list(check["argv"]), timeout=min(timeout, 30))
        if rc == 0:
            return "ready", out.splitlines()[0] if out else "status ok"
        detail = out.splitlines()[0] if out else f"status command exited {rc}"
        return "needs-auth", detail
    return "unchecked", "no cheap auth check — use --probe"


def check_bench_agent(
    agent_id: str,
    *,
    probe: bool = False,
    timeout: int = 90,
) -> dict[str, Any]:
    """Health-check one bench agent CLI adapter.

    Reports binary presence, a cheap auth signal (no model call), and — with
    ``probe=True`` — a real minimal prompt through the agent CLI. Probing is
    the only honest check for CLIs without a status command.
    """
    spec = BENCH_AGENTS.get(agent_id)
    if spec is None:
        raise ValueError(f"unknown bench agent: {agent_id}")
    result: dict[str, Any] = {
        "agent": agent_id,
        "label": spec.label,
        "binary": spec.binary,
        "installed": False,
        "status": "not-installed",
        "detail": "binary not on PATH",
        "fix": f"install {spec.label}",
        "probed": False,
    }
    binary_path = shutil.which(spec.binary)
    if binary_path is None:
        return result
    result["installed"] = True
    result["binary_path"] = binary_path
    result["fix"] = _AGENT_AUTH_CHECKS[agent_id]["fix"]

    status, detail = _auth_signal(agent_id, timeout=timeout)
    result["status"] = status
    result["detail"] = detail

    if not probe:
        return result

    with tempfile.TemporaryDirectory(prefix="attestline-probe-") as tmp:
        rc, out = _run_quiet(
            _probe_argv(agent_id, Path(tmp)),
            timeout=timeout,
            cwd=Path(tmp),
            env=_subprocess_env(agent_id),
        )
    result["probed"] = True
    snippet = " ".join(out.splitlines()[:2])[:200]
    # rc 0 alone doesn't prove success — some CLIs exit 0 on auth failure
    # (goose: "No provider configured") — the output must not match auth errors.
    if rc == 0 and not _looks_like_auth_error(out):
        result["status"] = "ready"
        result["detail"] = f"probe ok ({snippet or 'empty reply'})"
    elif status == "ready":
        # Cheap signal said ready but the live prompt failed — surface both.
        result["status"] = "probe-failed"
        result["detail"] = f"probe exited {rc}: {snippet or 'no output'}"
    else:
        result["status"] = "needs-auth"
        result["detail"] = f"probe exited {rc}: {snippet or 'no output'}"
    return result


def check_bench_agents(
    *,
    agent_id: str | None = None,
    probe: bool = False,
    timeout: int = 90,
) -> list[dict[str, Any]]:
    """Health-check every adapter (or one) used by ``bench-run``."""
    ids = [agent_id] if agent_id else bench_agent_ids()
    return [check_bench_agent(a, probe=probe, timeout=timeout) for a in ids]
