"use client";

import { useCallback, useEffect, useState } from "react";
import {
  ApiError,
  getAgentBenchHistory,
  getAgentBenchTasks,
  getAgentLeaderboard,
  getBenchmarks,
  runAgentBenchReference,
  scoreAgentBench,
  setBenchmarkOptIn,
} from "@/lib/api";
import type {
  AgentBenchHistoryResponse,
  AgentBenchReport,
  AgentBenchTaskInfo,
  AgentLeaderboardResponse,
  AgentTaskScore,
  AgentTranscript,
  BenchmarkReport,
} from "@/lib/types";

const METRIC_LABELS: Record<string, string> = {
  avg_alignment_score: "Avg alignment score",
  avg_findings_per_run: "Avg findings / run",
  regression_rate: "Regression rate",
};

interface RefRun {
  transcript: AgentTranscript;
  score: AgentTaskScore | null;
}

interface ExtForm {
  agent: string;
  transcriptJson: string;
  inputsJson: string;
}

const EMPTY_EXT_FORM: ExtForm = {
  agent: "",
  transcriptJson: "",
  inputsJson: "",
};

function taskWinners(
  rows: { agent: string; task_scores: Record<string, number> }[],
): { task: string; agent: string; score: number }[] {
  const best = new Map<string, { agent: string; score: number }>();
  for (const row of rows) {
    for (const [task, score] of Object.entries(row.task_scores ?? {})) {
      const cur = best.get(task);
      if (!cur || score > cur.score || (score === cur.score && row.agent < cur.agent)) {
        best.set(task, { agent: row.agent, score });
      }
    }
  }
  return [...best.entries()]
    .map(([task, v]) => ({ task, ...v }))
    .sort((a, b) => a.task.localeCompare(b.task));
}

function parseTaskInputs(raw: string): {
  diff_text: string;
  telemetry_events: Record<string, unknown>[];
} {
  if (!raw.trim()) return { diff_text: "", telemetry_events: [] };
  const parsed = JSON.parse(raw) as Record<string, unknown>;
  return {
    diff_text: typeof parsed.diff_text === "string" ? parsed.diff_text : "",
    telemetry_events: Array.isArray(parsed.telemetry_events)
      ? (parsed.telemetry_events as Record<string, unknown>[])
      : [],
  };
}

function parseTranscript(raw: string, agent: string, taskId: string): AgentTranscript {
  const parsed = JSON.parse(raw) as Record<string, unknown>;
  const calls = Array.isArray(parsed.calls) ? parsed.calls : [];
  return {
    agent: agent.trim() || "external-agent",
    task_id: taskId,
    calls: calls.map((c) => {
      const r = c as Record<string, unknown>;
      return {
        tool: String(r.tool ?? ""),
        is_error: r.is_error === true,
        arguments: (r.arguments ?? {}) as Record<string, unknown>,
      };
    }),
    final_answer: String(parsed.final_answer ?? ""),
    latency_ms:
      typeof parsed.latency_ms === "number" ? parsed.latency_ms : null,
    cost_usd: typeof parsed.cost_usd === "number" ? parsed.cost_usd : null,
  };
}

export default function BenchmarksView({
  repoRoot,
  prdMarkdown,
}: {
  repoRoot: string;
  prdMarkdown: string;
}) {
  const [report, setReport] = useState<BenchmarkReport | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [toggleErr, setToggleErr] = useState<string | null>(null);
  const [tasks, setTasks] = useState<AgentBenchTaskInfo[]>([]);
  const [refRuns, setRefRuns] = useState<Record<string, RefRun>>({});
  const [abBusy, setAbBusy] = useState<string | null>(null);
  const [abErr, setAbErr] = useState<string | null>(null);
  const [history, setHistory] = useState<AgentBenchHistoryResponse | null>(
    null,
  );
  const [leaderboard, setLeaderboard] = useState<AgentLeaderboardResponse | null>(
    null,
  );
  const [extOpen, setExtOpen] = useState<string | null>(null);
  const [extForms, setExtForms] = useState<Record<string, ExtForm>>({});
  const [extResults, setExtResults] = useState<
    Record<string, AgentBenchReport>
  >({});
  const [extBusy, setExtBusy] = useState<string | null>(null);
  const [extErr, setExtErr] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    try {
      setReport(await getBenchmarks());
      setError(null);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : String(e));
    }
    try {
      setTasks(await getAgentBenchTasks());
    } catch {
      setTasks([]);
    }
    try {
      setHistory(await getAgentBenchHistory());
    } catch {
      setHistory(null);
    }
    try {
      setLeaderboard(await getAgentLeaderboard());
    } catch {
      setLeaderboard(null);
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const toggle = async (optedIn: boolean) => {
    setBusy(true);
    setToggleErr(null);
    try {
      await setBenchmarkOptIn(optedIn);
      await refresh();
    } catch (e) {
      setToggleErr(e instanceof ApiError ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  const optedIn = report?.caller_opted_in === true;

  const taskInput = (taskId: string) => {
    const inputsJson = extForms[taskId]?.inputsJson ?? "";
    let extra: { diff_text: string; telemetry_events: Record<string, unknown>[] };
    try {
      extra = parseTaskInputs(inputsJson);
    } catch {
      extra = { diff_text: "", telemetry_events: [] };
    }
    return {
      task_id: taskId,
      repo_root: repoRoot,
      prd_markdown: prdMarkdown,
      prd_path: "PRD.md",
      ...extra,
    };
  };

  const runReference = async (taskId: string) => {
    setAbBusy(taskId);
    setAbErr(null);
    try {
      const transcript = await runAgentBenchReference(taskInput(taskId));
      const scored = await scoreAgentBench({
        ...taskInput(taskId),
        transcripts: [transcript],
      });
      setRefRuns((prev) => ({
        ...prev,
        [taskId]: { transcript, score: scored.scores[0] ?? null },
      }));
      await refresh();
    } catch (e) {
      setAbErr(e instanceof ApiError ? e.message : String(e));
    } finally {
      setAbBusy(null);
    }
  };

  const submitTranscript = async (task: AgentBenchTaskInfo) => {
    const form = extForms[task.id] ?? EMPTY_EXT_FORM;
    setExtBusy(task.id);
    setExtErr(null);
    try {
      const transcript = parseTranscript(
        form.transcriptJson,
        form.agent,
        task.id,
      );
      if (!transcript.calls.length && !transcript.final_answer.trim()) {
        throw new Error(
          "Transcript needs at least one tool call or a final_answer.",
        );
      }
      const report = await scoreAgentBench({
        ...taskInput(task.id),
        transcripts: [transcript],
      });
      setExtResults((prev) => ({ ...prev, [task.id]: report }));
      await refresh();
    } catch (e) {
      setExtErr(e instanceof Error ? e.message : String(e));
    } finally {
      setExtBusy(null);
    }
  };

  return (
    <section className="pane-spec" aria-labelledby="bm-heading">
      <div className="pane-head">
        <div>
          <h2 id="bm-heading" className="sr-only">
            Privacy-preserving benchmarks
          </h2>
          <div className="ver-eyebrow mono">Benchmarks · moat phase 8</div>
          <div className="ver-title">
            Cohort benchmarks, opt-in only, noise by design
          </div>
          <div className="ver-sub">
            Aggregate delivery metrics across organizations that explicitly
            consent. A k-anonymity floor withholds every number until enough
            orgs contribute, and each released value carries calibrated
            Laplace noise.
          </div>
        </div>
      </div>

      {error ? <div className="ver-error">{error}</div> : null}

      {report ? (
        <>
          {!report.configured ? (
            <div className="sched-cycle warn">
              {report.reason ||
                "Org registry or run history is not configured on this deployment."}
            </div>
          ) : null}

          <div className="bm-consent">
            <div className="bm-consent-text">
              <div className="bm-consent-title">
                {optedIn ? "Your org is opted in" : "Your org has not opted in"}
              </div>
              <div className="bm-consent-sub mono">
                {optedIn
                  ? "Your audit-run aggregates may contribute to cohort metrics once the k-anonymity floor is met. Only cohort means are ever released — never per-org rows."
                  : "Opt in to contribute anonymized aggregates (alignment score, findings per run, regression rate) to the cohort benchmark. Requires an org-admin credential."}
              </div>
            </div>
            <button
              type="button"
              className={optedIn ? "btn ghost" : "btn"}
              disabled={busy || report.caller_opted_in === null}
              onClick={() => void toggle(!optedIn)}
            >
              {busy
                ? "Saving…"
                : optedIn
                  ? "Opt out"
                  : "Opt in to benchmarks"}
            </button>
          </div>
          {toggleErr ? <div className="dec-error">{toggleErr}</div> : null}

          <div className="ver-stats">
            <div className="ver-stat">
              <div className="ver-stat-n mono">{report.opted_in_orgs}</div>
              <div className="ver-stat-l">opted in</div>
            </div>
            <div className="ver-stat">
              <div className="ver-stat-n mono">
                {report.contributing_orgs}
              </div>
              <div className="ver-stat-l">contributing</div>
            </div>
            <div className="ver-stat">
              <div className="ver-stat-n mono">{report.min_cohort}</div>
              <div className="ver-stat-l">k-anonymity floor</div>
            </div>
            <div className="ver-stat">
              <div className="ver-stat-n mono">ε={report.epsilon}</div>
              <div className="ver-stat-l">privacy budget</div>
            </div>
          </div>

          {report.released ? (
            <div className="bm-metrics">
              {Object.entries(report.metrics).map(([key, m]) => (
                <div key={key} className="bm-metric">
                  <div className="bm-metric-label">
                    {METRIC_LABELS[key] ?? key}
                  </div>
                  <div className="bm-metric-value mono">
                    {key === "regression_rate"
                      ? `${(m.value * 100).toFixed(1)}%`
                      : m.value.toFixed(1)}
                  </div>
                  <div className="bm-metric-meta mono">
                    ±{m.noise_scale.toFixed(1)} noise · sensitivity{" "}
                    {m.sensitivity.toFixed(2)} · {m.contributing_orgs} orgs
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <div className="sched-cycle">
              <strong>Aggregates withheld.</strong> {report.reason}
            </div>
          )}

          <div className="ver-foot mono">
            {report.note} Mechanism: {report.mechanism} noise, ε=
            {report.epsilon} per report. Orgs with no audit-run history do not
            count toward the floor.
          </div>
        </>
      ) : (
        <div className="ver-idle">
          <p>
            Benchmarks aggregate audit-run outcomes across opted-in
            organizations. Below the k-anonymity floor the API emits counts
            only — never values.
          </p>
        </div>
      )}

      <div className="ab-block">
        <div className="ver-eyebrow mono">Agent benchmark</div>
        <div className="ver-title" style={{ fontSize: 15 }}>
          Score any agent that drives the Attestline tool surface
        </div>
        <div className="ver-sub">
          Eight deterministic tasks covering all eight MCP tools. The
          semantic-audit task scores only the deterministic claim count —
          per-claim verdicts depend on the configured LLM.
          Ground truth is recomputed server-side from the same engines the
          tools wrap; each transcript is scored on tool coverage, call
          validity, verdict match, and efficiency. External agents submit
          recorded transcripts below or via{" "}
          <code>POST /v1/bench/agents/score</code>.
        </div>
        {abErr ? <div className="dec-error">{abErr}</div> : null}
        {extErr ? <div className="dec-error">{extErr}</div> : null}
        <div className="ab-tasks">
          {tasks.map((t) => {
            const run = refRuns[t.id];
            return (
              <div key={t.id} className="ab-task">
                <div className="ab-task-head">
                  <div>
                    <div className="ab-task-label">{t.label}</div>
                    <div className="ab-task-meta mono">
                      requires {t.required_tools.join(", ")} · ≤
                      {t.efficient_calls} calls for full efficiency credit
                    </div>
                  </div>
                  <div className="ab-task-actions">
                    <button
                      type="button"
                      className="btn ghost"
                      disabled={abBusy !== null || extBusy !== null}
                      onClick={() => void runReference(t.id)}
                    >
                      {abBusy === t.id ? "Running…" : "Run reference agent"}
                    </button>
                    <button
                      type="button"
                      className="btn ghost"
                      disabled={abBusy !== null || extBusy !== null}
                      onClick={() =>
                        setExtOpen(extOpen === t.id ? null : t.id)
                      }
                    >
                      {extOpen === t.id ? "Close form" : "Score agent"}
                    </button>
                  </div>
                </div>
                {run ? (
                  <div className="ab-result">
                    <div className="ab-score mono">
                      {run.score ? run.score.score : "—"}
                      <span className="ab-score-sub">
                        {run.score
                          ? `coverage ${Math.round(run.score.tool_coverage * 100)}% · verdict ${Math.round(run.score.verdict_match * 100)}% · eff ${Math.round(run.score.efficiency * 100)}%`
                          : "unscored"}
                      </span>
                    </div>
                    <div className="ab-answer">{run.transcript.final_answer}</div>
                    <div className="ab-calls mono">
                      {run.transcript.calls.map((c, i) => (
                        <span
                          key={i}
                          className={c.is_error ? "ab-call err" : "ab-call"}
                        >
                          {c.tool}
                          {c.is_error ? " ✗" : " ✓"}
                        </span>
                      ))}
                    </div>
                    {run.score?.notes.length ? (
                      <div className="ab-notes mono">
                        {run.score.notes.join(" · ")}
                      </div>
                    ) : null}
                  </div>
                ) : null}
                {extOpen === t.id ? (
                  <div className="ab-form">
                    <div className="ab-task-meta mono">{t.prompt}</div>
                    <input
                      className="dec-input"
                      placeholder="Agent name (e.g. claude-code, codex, cursor)"
                      value={
                        (extForms[t.id] ?? EMPTY_EXT_FORM).agent
                      }
                      onChange={(e) =>
                        setExtForms((prev) => ({
                          ...prev,
                          [t.id]: {
                            ...(prev[t.id] ?? EMPTY_EXT_FORM),
                            agent: e.target.value,
                          },
                        }))
                      }
                    />
                    <textarea
                      className="dec-input dec-textarea mono"
                      rows={7}
                      placeholder={
                        '{"calls":[{"tool":"attestline_drift","arguments":{"repo_root":".","prd_markdown":"..."}}],"final_answer":"...","latency_ms":1234,"cost_usd":0.01}'
                      }
                      value={(extForms[t.id] ?? EMPTY_EXT_FORM).transcriptJson}
                      onChange={(e) =>
                        setExtForms((prev) => ({
                          ...prev,
                          [t.id]: {
                            ...(prev[t.id] ?? EMPTY_EXT_FORM),
                            transcriptJson: e.target.value,
                          },
                        }))
                      }
                    />
                    <textarea
                      className="dec-input dec-textarea mono"
                      rows={3}
                      placeholder='Task inputs JSON (optional) — e.g. {"diff_text":"...","telemetry_events":[...]}. Used to recompute ground truth; also feeds the reference agent.'
                      value={(extForms[t.id] ?? EMPTY_EXT_FORM).inputsJson}
                      onChange={(e) =>
                        setExtForms((prev) => ({
                          ...prev,
                          [t.id]: {
                            ...(prev[t.id] ?? EMPTY_EXT_FORM),
                            inputsJson: e.target.value,
                          },
                        }))
                      }
                    />
                    <button
                      type="button"
                      className="btn"
                      disabled={
                        extBusy !== null ||
                        !(extForms[t.id] ?? EMPTY_EXT_FORM).transcriptJson
                          .trim()
                      }
                      onClick={() => void submitTranscript(t)}
                    >
                      {extBusy === t.id ? "Scoring…" : "Score transcript"}
                    </button>
                  </div>
                ) : null}
                {extResults[t.id] ? (
                  <ExtScoreResult report={extResults[t.id]} />
                ) : null}
              </div>
            );
          })}
        </div>
        {leaderboard && leaderboard.configured && leaderboard.rows.length > 0 ? (
          <div className="ab-history">
            <div className="ab-history-title mono">
              Agent leaderboard · {leaderboard.rows.length} agent
              {leaderboard.rows.length === 1 ? "" : "s"}
            </div>
            {leaderboard.rows.slice(0, 10).map((row, i) => (
              <div key={row.agent} className="ab-history-row mono">
                <span className="ab-history-task">
                  {i + 1}. {row.agent}
                </span>
                <span className="ab-history-scores">
                  mean {row.mean_score} · {row.tasks_covered}/8 tasks
                </span>
                <span className="ab-history-meta">
                  best {row.best_task || "—"} · worst {row.worst_task || "—"} ·{" "}
                  {row.total_runs} runs
                </span>
              </div>
            ))}
            {taskWinners(leaderboard.rows).length > 0 ? (
              <div className="ab-history-row mono">
                <span className="ab-history-task">best per task</span>
                <span className="ab-history-scores">
                  {taskWinners(leaderboard.rows)
                    .map((w) => `${w.task}: ${w.agent} ${w.score}`)
                    .join(" · ")}
                </span>
                <span className="ab-history-meta">latest score wins</span>
              </div>
            ) : null}
          </div>
        ) : null}
        {history && history.configured && history.entries.length > 0 ? (
          <div className="ab-history">
            <div className="ab-history-title mono">
              Score history · {history.entries.length} run
              {history.entries.length === 1 ? "" : "s"}
            </div>
            {history.entries.slice(0, 8).map((entry, i) => (
              <div key={i} className="ab-history-row mono">
                <span className="ab-history-task">{entry.task_id}</span>
                <span className="ab-history-scores">
                  {entry.scores
                    .map((s) => `${s.agent} ${s.score}`)
                    .join(" · ")}
                </span>
                <span className="ab-history-meta">
                  {entry.transcript_count} transcript
                  {entry.transcript_count === 1 ? "" : "s"} ·{" "}
                  {entry.timestamp.slice(0, 16).replace("T", " ")}
                </span>
              </div>
            ))}
          </div>
        ) : null}
        <div className="ver-foot mono">
          The reference agent is an oracle baseline — a scripted transcript
          executed through the real MCP tools/call surface. Scores are
          deterministic (no LLM judge): 40% tool coverage, 20% call validity,
          30% verdict match against recomputed ground truth, 10% efficiency.
          Scored runs persist to the audit log and appear in history above.
        </div>
      </div>
    </section>
  );
}

function ExtScoreResult({ report }: { report: AgentBenchReport }) {
  return (
    <div className="ab-result">
      <div className="ab-ext-head mono">
        External score · ranking:{" "}
        {report.ranking.length ? report.ranking.join(" > ") : "—"}
      </div>
      {report.scores.map((s, i) => (
        <div key={i} className="ab-ext-row">
          <div className="ab-score mono">
            {s.score}
            <span className="ab-score-sub">
              {s.agent} · cov {Math.round(s.tool_coverage * 100)}% · valid{" "}
              {Math.round(s.call_validity * 100)}% · verdict{" "}
              {Math.round(s.verdict_match * 100)}% · eff{" "}
              {Math.round(s.efficiency * 100)}%
            </span>
          </div>
          {s.notes.length ? (
            <div className="ab-notes mono">{s.notes.join(" · ")}</div>
          ) : null}
        </div>
      ))}
    </div>
  );
}
