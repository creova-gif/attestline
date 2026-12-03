"use client";

import { useMemo, useState } from "react";
import { fixPrd } from "@/lib/api";
import type {
  DriftReport,
  EdgeCaseChecklist,
  RepoMap,
} from "@/lib/types";

function changedLineCount(a: string, b: string): number {
  const count = (text: string) => {
    const m = new Map<string, number>();
    for (const line of text.split("\n")) {
      m.set(line, (m.get(line) ?? 0) + 1);
    }
    return m;
  };
  const ca = count(a);
  const cb = count(b);
  let diff = 0;
  for (const [line, n] of ca) {
    diff += Math.max(0, n - (cb.get(line) ?? 0));
  }
  for (const [line, n] of cb) {
    diff += Math.max(0, n - (ca.get(line) ?? 0));
  }
  return diff;
}

function severityTone(s: string): string {
  const v = s.toLowerCase();
  if (v === "critical" || v === "high") return "err";
  if (v === "medium") return "warn";
  return "dim";
}

export default function PrdEditorView({
  active = true,
  prdMarkdown,
  onPrdChange,
  auditedPrd,
  repoRoot,
  prdPath,
  repoMap,
  report,
  checklist,
  dirty,
  busy,
  onRunAudit,
  onRunChecklist,
}: {
  active?: boolean;
  prdMarkdown: string;
  onPrdChange: (md: string) => void;
  auditedPrd: string | null;
  repoRoot: string;
  prdPath: string;
  repoMap: RepoMap | null;
  report: DriftReport | null;
  checklist: EdgeCaseChecklist | null;
  dirty: boolean;
  busy: "audit" | "checklist" | null;
  onRunAudit?: () => void;
  onRunChecklist?: () => void;
}) {
  const [tab, setTab] = useState<"evidence" | "contracts" | "adrs">(
    "evidence",
  );
  const [fixState, setFixState] = useState<
    | { status: "idle" }
    | { status: "running" }
    | { status: "done"; fixed: number; applied: boolean }
    | { status: "error"; message: string }
  >({ status: "idle" });

  const lines = useMemo(() => prdMarkdown.split("\n"), [prdMarkdown]);
  const unsavedLines = useMemo(
    () =>
      dirty && auditedPrd !== null
        ? changedLineCount(prdMarkdown, auditedPrd)
        : 0,
    [dirty, auditedPrd, prdMarkdown],
  );
  const findings = report?.findings ?? [];
  const blocking = findings.filter(
    (f) => severityTone(f.severity) === "err",
  ).length;

  const applyRepairs = async () => {
    setFixState({ status: "running" });
    try {
      const res = await fixPrd({
        prd_markdown: prdMarkdown,
        repo_root: repoRoot,
        prd_path: prdPath,
        apply: true,
      });
      onPrdChange(res.updated_markdown);
      setFixState({
        status: "done",
        fixed: res.fixed_citations_count + res.fixed_types_count,
        applied: res.applied,
      });
    } catch (e) {
      setFixState({
        status: "error",
        message: e instanceof Error ? e.message : String(e),
      });
    }
  };

  const download = () => {
    const blob = new Blob([prdMarkdown], { type: "text/markdown" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = prdPath.split("/").pop() ?? "spec.md";
    a.click();
    URL.revokeObjectURL(url);
  };

  const contractTotal = repoMap
    ? repoMap.models.length +
      repoMap.routes.length +
      repoMap.telemetry.length +
      repoMap.adrs.length
    : 0;

  return (
    <div className="pred-view">
      <div className="pred-head">
        <div className="pred-crumb mono">
          <span className="pred-crumb-repo">{repoRoot}</span>
          {" / "}
          {prdPath}
        </div>
        <div className="pred-chips">
          <span
            className={`pred-chip ${repoMap ? "pred-chip-ok" : "pred-chip-off"}`}
          >
            {repoMap ? `INDEXED · ${contractTotal} CONTRACTS` : "NOT INDEXED"}
          </span>
          {dirty && (
            <span className="pred-chip pred-chip-warn">
              {unsavedLines} UNSAVED LINE{unsavedLines === 1 ? "" : "S"}
            </span>
          )}
          {report && (
            <span
              className={`pred-chip ${blocking > 0 ? "pred-chip-err" : "pred-chip-ok"}`}
            >
              {blocking > 0
                ? `${blocking} BLOCKING`
                : `${report.alignment_score.overall_score}/100`}
            </span>
          )}
        </div>
        <div className="pred-head-actions">
          <button
            type="button"
            className="pred-btn"
            onClick={download}
            title="Download spec markdown"
          >
            Export .md
          </button>
          <button
            type="button"
            className="pred-btn pred-btn-primary"
            onClick={() => onRunAudit?.()}
            disabled={busy === "audit"}
          >
            {busy === "audit" ? "Auditing…" : "Run audit"}
          </button>
        </div>
      </div>

      <div className="pred-body">
        <div className="pred-editor-wrap">
          <div className="pred-editor">
            <div className="pred-gutter mono" aria-hidden="true">
              {lines.map((_, i) => (
                <div key={i}>{i + 1}</div>
              ))}
            </div>
            <textarea
              className="pred-textarea mono"
              value={prdMarkdown}
              onChange={(e) => onPrdChange(e.target.value)}
              spellCheck={false}
              aria-label={`Edit ${prdPath}`}
            />
          </div>
          {findings.length > 0 && (
            <div className="pred-findings">
              <div className="pred-panel-label mono">DRIFT · {findings.length}</div>
              {findings.slice(0, 4).map((f, i) => (
                <div key={i} className="pred-finding">
                  <span
                    className={`pred-mark pred-mark-${severityTone(f.severity)}`}
                  >
                    {severityTone(f.severity) === "err"
                      ? "×"
                      : severityTone(f.severity) === "warn"
                        ? "Δ"
                        : "◌"}
                  </span>
                  <div>
                    <div className="pred-finding-ref mono">
                      {f.spec_reference}
                    </div>
                    <div className="pred-finding-msg">{f.message}</div>
                    {f.remediation && (
                      <div className="pred-finding-fix mono">
                        {f.remediation}
                      </div>
                    )}
                  </div>
                </div>
              ))}
              {findings.length > 4 && (
                <div className="pred-more mono">
                  + {findings.length - 4} more in Drift findings
                </div>
              )}
            </div>
          )}
        </div>

        <aside className="pred-side">
          <div className="pred-tabs" role="tablist">
            {(["evidence", "contracts", "adrs"] as const).map((t) => (
              <button
                key={t}
                type="button"
                role="tab"
                aria-selected={tab === t}
                className={`pred-tab${tab === t ? " pred-tab-active" : ""}`}
                onClick={() => setTab(t)}
              >
                {t}
              </button>
            ))}
          </div>

          {tab === "evidence" && (
            <div className="pred-tab-body">
              {report ? (
                <>
                  <div className="pred-kv">
                    <span className="mono">citations checked</span>
                    <span className="mono">
                      {report.total_citations_checked}
                    </span>
                  </div>
                  <div className="pred-kv">
                    <span className="mono">fabricated</span>
                    <span
                      className={`mono ${report.fabricated_citations_count > 0 ? "pred-kv-bad" : ""}`}
                    >
                      {report.fabricated_citations_count}
                    </span>
                  </div>
                  <div className="pred-kv">
                    <span className="mono">matched contracts</span>
                    <span className="mono">
                      {report.matched_contracts}/
                      {report.total_spec_contracts}
                    </span>
                  </div>
                  {report.findings
                    .filter((f) => f.code_citation)
                    .slice(0, 6)
                    .map((f, i) => (
                      <div key={i} className="pred-evidence-item mono">
                        <span className="pred-evidence-cite">
                          {f.code_citation}
                        </span>
                        <span className="pred-evidence-spec">
                          {f.spec_reference}
                        </span>
                      </div>
                    ))}
                </>
              ) : (
                <p className="pred-muted">
                  Run an audit to populate evidence — citations checked,
                  fabricated count, and contract matches.
                </p>
              )}
            </div>
          )}

          {tab === "contracts" && (
            <div className="pred-tab-body">
              {repoMap ? (
                <>
                  <div className="pred-kv">
                    <span className="mono">models</span>
                    <span className="mono">{repoMap.models.length}</span>
                  </div>
                  <div className="pred-kv">
                    <span className="mono">routes</span>
                    <span className="mono">{repoMap.routes.length}</span>
                  </div>
                  <div className="pred-kv">
                    <span className="mono">telemetry</span>
                    <span className="mono">
                      {repoMap.telemetry.length}
                    </span>
                  </div>
                  <div className="pred-kv">
                    <span className="mono">files indexed</span>
                    <span className="mono">
                      {repoMap.indexed_files.length}
                    </span>
                  </div>
                  {repoMap.models.slice(0, 8).map((m) => (
                    <div key={m.name} className="pred-contract mono">
                      {m.name}
                      <span className="pred-contract-cite">
                        {m.file_path}:{m.line}
                      </span>
                    </div>
                  ))}
                  {repoMap.models.length > 8 && (
                    <div className="pred-more mono">
                      + {repoMap.models.length - 8} more models
                    </div>
                  )}
                </>
              ) : (
                <p className="pred-muted">
                  Index the repository to list contracts.
                </p>
              )}
            </div>
          )}

          {tab === "adrs" && (
            <div className="pred-tab-body">
              {repoMap && repoMap.adrs.length > 0 ? (
                repoMap.adrs.map((a) => (
                  <div key={a.adr_id} className="pred-adr">
                    <div className="pred-adr-head mono">
                      <span>{a.adr_id}</span>
                      <span className="pred-adr-status">{a.status}</span>
                    </div>
                    <div className="pred-adr-title">{a.title}</div>
                    <div className="pred-adr-cite mono">
                      {a.file_path}:{a.line}
                    </div>
                  </div>
                ))
              ) : (
                <p className="pred-muted">
                  No ADRs indexed — the extractor needs a `Status:` line and
                  skips `000-template`.
                </p>
              )}
            </div>
          )}
        </aside>
      </div>

      {checklist && checklist.items.length > 0 && (
        <div className="pred-edge">
          <div className="pred-panel-label mono">
            EDGE CASES · generated checklist · {checklist.total_items} items ·{" "}
            {checklist.p0_count} P0
          </div>
          <p className="pred-muted pred-edge-note">
            Deterministic engine output — verify each item against the code
            before relying on it. Not model-generated, not verified evidence.
          </p>
          <ul className="pred-edge-list">
            {checklist.items.slice(0, 5).map((item, i) => (
              <li key={i} className="pred-edge-item">
                <span className="pred-edge-box" aria-hidden="true" />
                <div>
                  <div className="pred-edge-scenario">{item.scenario}</div>
                  <div className="pred-edge-meta mono">
                    {item.priority} · {item.category} · {item.citation}
                  </div>
                </div>
              </li>
            ))}
          </ul>
          {checklist.items.length > 5 && (
            <div className="pred-more mono">
              + {checklist.items.length - 5} more — see Edge cases view
            </div>
          )}
          {onRunChecklist && (
            <button
              type="button"
              className="pred-btn"
              onClick={onRunChecklist}
              disabled={busy === "checklist"}
            >
              {busy === "checklist" ? "Generating…" : "Regenerate checklist"}
            </button>
          )}
        </div>
      )}

      <div className="pred-footer">
        <div className="pred-footer-status">
          {dirty ? (
            <>
              <span className="pred-footer-warn">
                {unsavedLines} unsaved line{unsavedLines === 1 ? "" : "s"} —
                findings reflect the last audit, not this buffer.
              </span>
              {auditedPrd !== null && (
                <button
                  type="button"
                  className="pred-btn"
                  onClick={() => onPrdChange(auditedPrd)}
                >
                  Discard changes
                </button>
              )}
            </>
          ) : (
            <span className="pred-footer-clean">
              Spec matches the last audited revision.
            </span>
          )}
        </div>
        <div className="pred-footer-actions">
          <button
            type="button"
            className="pred-btn"
            onClick={() => void applyRepairs()}
            disabled={fixState.status === "running"}
            title="Rewrite stale citations and field types, then write the file (POST /v1/fix-prd apply)"
          >
            {fixState.status === "running"
              ? "Repairing…"
              : "Apply citation repairs"}
          </button>
          <button
            type="button"
            className="pred-btn pred-btn-primary"
            onClick={() => onRunAudit?.()}
            disabled={busy === "audit"}
          >
            {busy === "audit" ? "Auditing…" : "Save & run audit"}
          </button>
        </div>
      </div>
      {fixState.status === "done" && (
        <div className="pred-fix-note mono">
          {fixState.fixed} repair{fixState.fixed === 1 ? "" : "s"}
          {fixState.applied
            ? ` applied — ${prdPath} written on the server`
            : " — preview only, nothing written"}
        </div>
      )}
      {fixState.status === "error" && (
        <div className="pred-fix-note pred-fix-err mono">
          repair failed: {fixState.message}
        </div>
      )}
      <p className="pred-honest mono">
        edits live in the workspace buffer — the only server-side spec write
        is POST /v1/fix-prd (citation/type repairs, traversal-guarded,
        audit-logged). No revisions, comments, or branch tracking exist.
      </p>
    </div>
  );
}
