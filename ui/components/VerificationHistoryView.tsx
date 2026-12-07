"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { getAuditRuns } from "@/lib/api";
import type { AuditRunRecord, AuditRunsResponse } from "@/lib/types";

function shortTime(ts: string): string {
  const d = new Date(ts);
  if (Number.isNaN(d.getTime())) return ts;
  return d.toISOString().slice(5, 16).replace("T", " ");
}

function repoLabel(root: string): string {
  const trimmed = root.replace(/\/+$/, "");
  if (trimmed === "" || trimmed === ".") return "workspace";
  return trimmed.split("/").pop() ?? trimmed;
}

function statusTone(status: AuditRunRecord["status"]): "v" | "d" | "b" | "u" {
  switch (status) {
    case "DONE":
      return "v";
    case "DONE_WITH_CONCERNS":
      return "d";
    case "BLOCKED":
      return "b";
    default:
      return "u";
  }
}

function statusLabel(status: AuditRunRecord["status"]): string {
  return status.toLowerCase().replace(/_/g, " ");
}

function trendOf(runs: AuditRunRecord[], index: number): number | null {
  const next = runs[index + 1];
  return next ? runs[index].score - next.score : null;
}

function TrendRow({ runs }: { runs: AuditRunRecord[] }) {
  const window = runs.slice(0, 7).reverse(); // oldest → newest
  if (window.length === 0) return null;
  const max = 100;
  const latest = runs[0];
  const gap = latest ? 80 - latest.score : 0;
  return (
    <div className="vh-trend">
      <div className="vh-trend-head mono">
        ALIGNMENT TREND · LAST {window.length} RUN{window.length === 1 ? "" : "S"}
        <span className="vh-threshold">threshold ≥80</span>
      </div>
      <div className="vh-bars">
        {window.map((run, i) => (
          <div className="vh-bar-col" key={`${run.timestamp}-${i}`}>
            <div
              className={`vh-bar${run.score >= 80 ? " pass" : ""}`}
              style={{ height: `${Math.max(4, (run.score / max) * 90)}px` }}
              title={`${shortTime(run.timestamp)} · ${run.score}/100`}
            />
            <span className="vh-bar-score mono">{run.score}</span>
          </div>
        ))}
        <div className="vh-bar-threshold" style={{ bottom: "24px" }} />
      </div>
      {latest ? (
        <div className="vh-trend-note">
          current {latest.score}/100
          {gap > 0 ? ` · −${gap} to pass` : gap === 0 ? " · at threshold" : ` · +${-gap} above threshold`}
        </div>
      ) : null}
      <p className="field-note" style={{ margin: "8px 0 0" }}>
        Engine runs are deterministic — same index, same result. History is
        recorded when <span className="mono">ATTESTLINE_RUN_HISTORY</span> is
        configured on the server.
      </p>
    </div>
  );
}

function RunRow({
  run,
  index,
  runs,
  expanded,
  onToggle,
  onSelect,
}: {
  run: AuditRunRecord;
  index: number;
  runs: AuditRunRecord[];
  expanded: boolean;
  onToggle: () => void;
  onSelect: () => void;
}) {
  const delta = trendOf(runs, index);
  const tone = statusTone(run.status);
  return (
    <div className="vh-row">
      <button
        type="button"
        className="vh-line"
        onClick={() => {
          onToggle();
          onSelect();
        }}
        aria-expanded={expanded}
      >
        <span className="vh-ts mono">{shortTime(run.timestamp)}</span>
        <span className="vh-repo mono" title={run.repo_root}>
          {repoLabel(run.repo_root)}
        </span>
        <span className="vh-score mono">
          {run.score}
          {delta !== null && delta !== 0 ? (
            <span className={delta > 0 ? "vh-up" : "vh-down"}>
              {delta > 0 ? " ↑" : " ↓"}
              {Math.abs(delta)}
            </span>
          ) : delta === 0 ? (
            <span className="vh-flat"> —</span>
          ) : null}
        </span>
        <span className="vh-findings">
          {run.findings_total} finding{run.findings_total === 1 ? "" : "s"}
          {run.findings_critical > 0 ? ` · ${run.findings_critical} critical` : ""}
        </span>
        <span className={`chip ${tone}`}>{statusLabel(run.status)}</span>
        <span className="vh-chevron">{expanded ? "⌄" : "›"}</span>
      </button>
      {expanded ? (
        <div className="vh-detail">
          <div className="vh-detail-line mono">
            {run.matched_contracts}/{run.total_spec_contracts} spec contracts
            matched · {run.citations_checked} citations checked ·{" "}
            {run.fabricated_citations} fabricated
          </div>
          <div className="vh-detail-line mono">
            verifier: {run.verifier} · {run.prd_path} · org {run.org_id || "—"}
          </div>
        </div>
      ) : null}
    </div>
  );
}

function exportJson(run: AuditRunRecord) {
  const blob = new Blob([JSON.stringify(run, null, 2)], {
    type: "application/json",
  });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `audit-run-${run.timestamp.replace(/[:.]/g, "-")}.json`;
  a.click();
  URL.revokeObjectURL(url);
}

function exportMarkdown(run: AuditRunRecord) {
  const md = [
    `# Audit run — ${shortTime(run.timestamp)}`,
    "",
    `- repo: \`${run.repo_root}\``,
    `- spec: \`${run.prd_path}\``,
    `- verifier: ${run.verifier}`,
    `- status: ${statusLabel(run.status)}`,
    `- alignment score: ${run.score}/100`,
    `- spec contracts: ${run.matched_contracts}/${run.total_spec_contracts} matched`,
    `- citations: ${run.citations_checked} checked, ${run.fabricated_citations} fabricated`,
    `- findings: ${run.findings_total} total, ${run.findings_critical} critical`,
    "",
    "> Generated from persisted run history — summaries only, not a full report.",
  ].join("\n");
  const blob = new Blob([md], { type: "text/markdown" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `audit-run-${run.timestamp.replace(/[:.]/g, "-")}.md`;
  a.click();
  URL.revokeObjectURL(url);
}

export default function VerificationHistoryView() {
  const [result, setResult] = useState<AuditRunsResponse | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [selected, setSelected] = useState<AuditRunRecord | null>(null);
  const latestRequest = useRef(0);

  const load = useCallback(async () => {
    const requestId = ++latestRequest.current;
    setBusy(true);
    setError(null);
    try {
      const next = await getAuditRuns(200);
      if (requestId === latestRequest.current) setResult(next);
    } catch (exc) {
      if (requestId === latestRequest.current) {
        setError(exc instanceof Error ? exc.message : String(exc));
      }
    } finally {
      if (requestId === latestRequest.current) setBusy(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const runs = result?.runs ?? [];
  const latest = runs[0] ?? null;

  return (
    <section className="pane-spec" aria-labelledby="verification-history-heading">
      <div className="pane-head">
        <h2 id="verification-history-heading" className="sr-only">
          Verification history
        </h2>
        <span className="tab on">Verification history</span>
        <span className="meta-right">
          {result?.configured
            ? `${runs.length} run${runs.length === 1 ? "" : "s"} recorded`
            : "history not configured"}
        </span>
      </div>

      <div className="scroll">
        {error ? (
          <p className="error-banner" role="alert">
            {error}
          </p>
        ) : null}

        {!result ? (
          <p className="empty-note">
            {busy ? "Loading run history…" : "No audit data yet."}
          </p>
        ) : !result.configured ? (
          <p className="empty-note">
            No run-history store configured — set{" "}
            <span className="mono">ATTESTLINE_RUN_HISTORY</span> to a JSONL path
            to persist drift-audit runs for this view.
          </p>
        ) : runs.length === 0 ? (
          <p className="empty-note">
            No audit runs recorded yet — run a drift audit and it will appear
            here.
          </p>
        ) : (
          <>
            <div className="vh-table">
              <div className="vh-head mono">
                <span className="vh-ts-head">Run · timestamp</span>
                <span className="vh-repo-head">Repo</span>
                <span className="vh-score-head">Score</span>
                <span className="vh-findings-head">Findings</span>
                <span className="vh-status-head">Status</span>
                <span className="vh-chev-head" />
              </div>
              {runs.map((run, i) => {
                const id = `${run.timestamp}-${i}`;
                return (
                  <RunRow
                    key={id}
                    run={run}
                    index={i}
                    runs={runs}
                    expanded={expandedId === id}
                    onToggle={() =>
                      setExpandedId((cur) => (cur === id ? null : id))
                    }
                    onSelect={() => setSelected(run)}
                  />
                );
              })}
            </div>

            <TrendRow runs={runs} />

            {selected ? (
              <div className="vh-export">
                <div className="vh-export-head">
                  <span className="mono">
                    EXPORT · RUN @ {shortTime(selected.timestamp)}
                  </span>
                  <span className="vh-export-meta mono">
                    score {selected.score}/100 · {selected.findings_total}{" "}
                    findings · {selected.findings_critical} critical
                  </span>
                </div>
                <div className="vh-formats">
                  <button
                    type="button"
                    className="btn ghost"
                    onClick={() => exportMarkdown(selected)}
                  >
                    Markdown
                  </button>
                  <button
                    type="button"
                    className="btn ghost"
                    onClick={() => exportJson(selected)}
                  >
                    JSON
                  </button>
                </div>
                <p className="field-note" style={{ margin: "8px 0 0" }}>
                  Exports contain the persisted run summary. Full-fidelity
                  reports (SARIF, PDF) are generated from live audit results in
                  the API, not from history.
                </p>
              </div>
            ) : null}
          </>
        )}
      </div>
    </section>
  );
}
