"use client";

import { useCallback, useEffect, useState } from "react";
import {
  ApiError,
  getPlaybooks,
  runAgentWorkflow,
} from "@/lib/api";
import type { AgentRunResult, PlaybookEntry, PlaybookReport } from "@/lib/types";

function PlaybookCard({
  pb,
  repoRoot,
  prdPath,
  prdMarkdown,
  onRan,
}: {
  pb: PlaybookEntry;
  repoRoot: string;
  prdPath: string;
  prdMarkdown: string;
  onRan: () => void;
}) {
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<AgentRunResult | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const st = pb.stats;

  const run = async () => {
    setBusy(true);
    setErr(null);
    try {
      setResult(
        await runAgentWorkflow({
          workflow: pb.name,
          prd_markdown: prdMarkdown,
          repo_root: repoRoot,
          prd_path: prdPath,
          offline: true,
        }),
      );
      onRan();
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="pb-card">
      <div className="pb-card-head">
        <div>
          <div className="pb-name">{pb.label}</div>
          <div className="pb-desc">{pb.description}</div>
        </div>
        <button
          type="button"
          className="btn-primary"
          disabled={busy}
          onClick={() => void run()}
        >
          {busy ? "Running…" : "Run playbook"}
        </button>
      </div>

      <div className="pb-steps mono">
        {pb.steps.map((s, i) => (
          <span key={s.id} className="pb-step">
            {i + 1}. {s.label}
          </span>
        ))}
      </div>

      <div className="pb-stats mono">
        <span>{st.runs} runs</span>
        <span className="pb-ok">{st.verified_runs} verified</span>
        {st.failed_runs > 0 ? (
          <span className="pb-bad">{st.failed_runs} failed</span>
        ) : null}
        {st.unverified_runs > 0 ? (
          <span className="pb-dim">{st.unverified_runs} unverified</span>
        ) : null}
        {st.last_verdict ? <span>last: {st.last_verdict}</span> : null}
      </div>

      {st.step_failures.length > 0 ? (
        <div className="pb-stepfails mono">
          {st.step_failures.map((f) => (
            <span key={f.step_id}>
              {f.step_id}: {f.failures}/{f.runs_observed} runs
            </span>
          ))}
        </div>
      ) : null}

      {st.adjustments.length > 0 ? (
        <div className="pb-adjust">
          {st.adjustments.map((a) => (
            <div key={a} className="pb-adjust-item">
              {a}
            </div>
          ))}
        </div>
      ) : null}

      {err ? <div className="dec-error">{err}</div> : null}

      {result ? (
        <div className="pb-result">
          <div className="pb-result-head mono">
            {result.workflow} ·{" "}
            {result.ship_recommendation ?? result.verdict ?? "done"}
            {result.headline ? ` — ${result.headline}` : ""}
          </div>
          <div className="pb-result-steps">
            {result.steps.map((s) => (
              <span
                key={s.id}
                className={`pb-rstep ${s.status}`}
                title={s.summary}
              >
                {s.status === "done" ? "✓" : s.status === "failed" ? "×" : "○"}{" "}
                {s.label}
              </span>
            ))}
          </div>
        </div>
      ) : null}
    </div>
  );
}

export default function PlaybooksView({
  repoRoot,
  prdPath,
  prdMarkdown,
}: {
  repoRoot: string;
  prdPath: string;
  prdMarkdown: string;
}) {
  const [report, setReport] = useState<PlaybookReport | null>(null);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    try {
      setReport(await getPlaybooks());
      setError(null);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : String(e));
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  return (
    <section className="pane-spec" aria-labelledby="pb-heading">
      <div className="pane-head">
        <div>
          <h2 id="pb-heading" className="sr-only">
            Execution playbooks
          </h2>
          <div className="ver-eyebrow mono">Playbooks · moat phase 7</div>
          <div className="ver-title">Pipelines that prove themselves run over run</div>
          <div className="ver-sub">
            Named deterministic workflows with outcome tracking: every run is
            audit-logged, verified runs (zero failed steps) build the stats,
            and flaky steps surface as explicit adjustment suggestions.
          </div>
        </div>
      </div>

      {error ? <div className="ver-error">{error}</div> : null}

      {report ? (
        <>
          {!report.configured ? (
            <div className="sched-cycle warn">
              Audit persistence is not configured on this deployment —
              playbook stats will stay empty until ATTESTLINE_AUDIT_LOG (or the
              configured store) is set. Runs still execute.
            </div>
          ) : null}
          <div className="pb-list">
            {report.playbooks.map((pb) => (
              <PlaybookCard
                key={pb.name}
                pb={pb}
                repoRoot={repoRoot}
                prdPath={prdPath}
                prdMarkdown={prdMarkdown}
                onRan={() => void refresh()}
              />
            ))}
          </div>
          <div className="ver-foot mono">
            {report.note} Stats scanned: {report.events_scanned} audit event
            {report.events_scanned === 1 ? "" : "s"}. Runs execute offline
            (deterministic engine) — the PM verdict step uses the configured
            LLM when available.
          </div>
        </>
      ) : (
        <div className="ver-idle">
          <p>
            Execution playbooks: fixed multi-step pipelines (drift audit,
            checklists, coverage, repair scan, PM verdict) whose value is
            verified by outcome — not asserted.
          </p>
        </div>
      )}
    </section>
  );
}
