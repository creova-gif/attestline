"use client";

import { useCallback, useState } from "react";
import { runReleaseNotes } from "@/lib/api";
import type {
  ReleaseNotesEntry,
  ReleaseNotesReport,
} from "@/lib/types";

const KIND_ORDER = ["model", "route", "telemetry", "adr"] as const;

export default function ReleaseNotesView({
  repoRoot,
  prdPath,
  prdMarkdown,
}: {
  repoRoot: string;
  prdPath: string;
  prdMarkdown: string;
}) {
  const [version, setVersion] = useState("Unreleased");
  const [diffText, setDiffText] = useState("");
  const [report, setReport] = useState<ReleaseNotesReport | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const run = useCallback(async () => {
    setBusy(true);
    setError(null);
    try {
      setReport(
        await runReleaseNotes({
          prd_markdown: prdMarkdown,
          diff_text: diffText,
          repo_root: repoRoot,
          prd_path: prdPath,
          version,
        }),
      );
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : String(exc));
    } finally {
      setBusy(false);
    }
  }, [prdMarkdown, diffText, repoRoot, prdPath, version]);

  const byKind = (kind: ReleaseNotesEntry["contract_kind"]) =>
    report?.entries.filter((entry) => entry.contract_kind === kind) ?? [];

  const coverage = report?.scope_coverage;

  return (
    <section className="pane-spec" aria-labelledby="release-notes-heading">
      <div className="pane-head">
        <h2 id="release-notes-heading" className="sr-only">
          Release notes
        </h2>
        <span className="tab on">Release notes</span>
        <span className="meta-right">verified claims · generated text labeled</span>
      </div>

      <div className="scroll">
        <div className="form-row">
          <label className="rail-field">
            Version
            <input
              type="text"
              value={version}
              onChange={(event) => setVersion(event.target.value)}
            />
          </label>
          <button
            type="button"
            className="btn"
            disabled={busy || diffText.trim() === ""}
            onClick={() => void run()}
          >
            {busy ? "Generating…" : "Generate"}
          </button>
        </div>

        <h3 className="section-title">
          <label htmlFor="diff-source">
            Diff text — required to scope the notes
          </label>
        </h3>
        <textarea
          id="diff-source"
          className="prd-source"
          value={diffText}
          onChange={(event) => setDiffText(event.target.value)}
          placeholder="paste a unified diff (git diff output) to scope the notes"
          spellCheck={false}
          rows={5}
        />

        {error ? (
          <p className="error-banner" role="alert">
            {error}
          </p>
        ) : null}

        {!report ? (
          <p className="empty-note">
            Paste a unified diff (e.g. <code>git diff main...HEAD</code>) and
            generate release notes scoped to the changed contracts.
          </p>
        ) : (
          <>
            <div className="score-strip">
              <span className={`chip status-${report.drift_status.toLowerCase()}`}>
                {report.drift_status}
              </span>
              <span>alignment {report.alignment_score}/100</span>
              <span>{report.changed_files_count} changed files</span>
              <span className="mono">{report.prd_path}</span>
            </div>

            {coverage ? (
              <div className="ev-card">
                <div className="ev-head">
                  Scope coverage — {coverage.covered_contracts}/
                  {coverage.total_repo_contracts} contracts
                </div>
                <div className="ev-body">
                  <div className="bar" role="progressbar" aria-valuenow={coverage.coverage_percent} aria-valuemin={0} aria-valuemax={100}>
                    <div
                      className="bar-fill"
                      style={{ width: `${coverage.coverage_percent}%` }}
                    />
                  </div>
                  <span className="remediation">
                    {coverage.coverage_percent.toFixed(0)}% of repo contracts
                    are referenced in the spec
                  </span>
                  {coverage.uncovered_models.length > 0 ? (
                    <span className="remediation">
                      uncovered models:{" "}
                      {coverage.uncovered_models.join(", ")}
                    </span>
                  ) : null}
                  {coverage.uncovered_routes.length > 0 ? (
                    <span className="remediation">
                      uncovered routes:{" "}
                      {coverage.uncovered_routes.join(", ")}
                    </span>
                  ) : null}
                  {coverage.uncovered_telemetry.length > 0 ? (
                    <span className="remediation">
                      uncovered telemetry:{" "}
                      {coverage.uncovered_telemetry.join(", ")}
                    </span>
                  ) : null}
                  {coverage.uncovered_adrs.length > 0 ? (
                    <span className="remediation">
                      uncovered ADRs: {coverage.uncovered_adrs.join(", ")}
                    </span>
                  ) : null}
                </div>
              </div>
            ) : null}

            {KIND_ORDER.map((kind) => {
              const entries = byKind(kind);
              if (entries.length === 0) return null;
              return (
                <div key={kind}>
                  <h3 className="section-title">
                    {kind}s ({entries.length})
                  </h3>
                  {entries.map((entry) => (
                    <div className="ev-card" key={`${kind}-${entry.citation}`}>
                      <div className="ev-head">
                        <span
                          className={`chip ${entry.covered_in_prd ? "v" : "d"}`}
                        >
                          {entry.covered_in_prd ? "covered" : "uncovered"}
                        </span>
                        {entry.name}
                        <code className="cite">{entry.citation}</code>
                      </div>
                      {entry.summary ? (
                        <div className="ev-body">{entry.summary}</div>
                      ) : null}
                    </div>
                  ))}
                </div>
              );
            })}

            <h3 className="section-title">Generated markdown</h3>
            <pre className="mono-block">{report.markdown}</pre>
            <p className="field-note">
              Entries marked covered are verified against the spec; the prose
              summary is generated and should be reviewed before publishing.
            </p>
          </>
        )}
      </div>
    </section>
  );
}
