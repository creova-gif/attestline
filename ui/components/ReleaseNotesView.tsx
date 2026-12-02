"use client";

import { useCallback, useMemo, useState } from "react";
import { runReleaseNotes } from "@/lib/api";
import type {
  ReleaseNotesEntry,
  ReleaseNotesReport,
} from "@/lib/types";

const KIND_ORDER = ["model", "route", "telemetry", "adr"] as const;

function kindRank(kind: ReleaseNotesEntry["contract_kind"]): number {
  return KIND_ORDER.indexOf(kind);
}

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

  const ordered = useMemo(() => {
    if (!report) return [];
    return [...report.entries].sort(
      (a, b) =>
        Number(b.covered_in_prd) - Number(a.covered_in_prd) ||
        kindRank(a.contract_kind) - kindRank(b.contract_kind),
    );
  }, [report]);

  const citations = useMemo(() => {
    const seen = new Map<string, number>();
    for (const entry of ordered) {
      if (!seen.has(entry.citation)) {
        seen.set(entry.citation, seen.size + 1);
      }
    }
    return seen;
  }, [ordered]);

  const exportMarkdown = useCallback(() => {
    if (!report) return;
    const blob = new Blob([report.markdown], {
      type: "text/markdown;charset=utf-8",
    });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = `release-notes-${report.version.replace(/[^\w.-]+/g, "-")}.md`;
    anchor.click();
    URL.revokeObjectURL(url);
  }, [report]);

  return (
    <section className="pane-spec" aria-labelledby="release-notes-heading">
      <div className="pane-head">
        <h2 id="release-notes-heading" className="sr-only">
          Release notes
        </h2>
        <span className="tab on">
          {report ? `${report.version} — RELEASE NOTES` : "Release notes"}
        </span>
        <span className="meta-right">
          {report ? (
            <button
              type="button"
              className="btn rn-export"
              onClick={exportMarkdown}
            >
              Export .md
            </button>
          ) : (
            "verified claims · generated text labeled"
          )}
        </span>
      </div>

      <div className="scroll">
        <div className="rn-controls">
          <label className="rail-field rn-version">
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

        <label className="rn-diff-label" htmlFor="diff-source">
          Diff text — required to scope the notes
        </label>
        <textarea
          id="diff-source"
          className="prd-source rn-diff"
          value={diffText}
          onChange={(event) => setDiffText(event.target.value)}
          placeholder="paste a unified diff (git diff output) to scope the notes"
          spellCheck={false}
          rows={4}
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
          <div className="rn-doc">
            <h3 className="rn-title">
              {report.version} —{" "}
              {report.drift_status === "DONE" ? "verified" : "draft"} release
            </h3>
            <p className="rn-meta mono">
              generated from {report.prd_path} ·{" "}
              {report.changed_files_count} changed files · alignment{" "}
              {report.alignment_score}/100 · every line below is cited or
              marked
            </p>
            <div className="rn-chips">
              <span
                className={`chip status-${report.drift_status.toLowerCase()}`}
              >
                {report.drift_status}
              </span>
              <span className="chip mono">
                {ordered.filter((e) => e.covered_in_prd).length}/
                {ordered.length} verified
              </span>
            </div>

            <div className="rn-lines">
              {ordered.map((entry) => (
                <div className="rn-line" key={`${entry.contract_kind}-${entry.citation}-${entry.name}`}>
                  <span
                    className={`rn-mark mono ${entry.covered_in_prd ? "ok" : "warn"}`}
                  >
                    {entry.covered_in_prd ? "✓" : "~"}
                  </span>
                  <span className="rn-line-body">
                    {entry.summary || entry.name}
                    <span className="rn-cite mono">
                      [{citations.get(entry.citation)}] {entry.citation}
                    </span>
                  </span>
                </div>
              ))}
            </div>

            <div className="rn-generated">
              <div className="rn-generated-eyebrow mono">
                ◈ GENERATED — UNVERIFIED
              </div>
              <p className="rn-generated-body">{report.markdown}</p>
              <p className="rn-generated-note">
                Model output — review before export.
              </p>
            </div>

            {citations.size > 0 ? (
              <div className="rn-citations">
                <div className="rn-citations-label mono">CITATIONS</div>
                {[...citations.entries()].map(([citation, index]) => (
                  <div className="rn-citation mono" key={citation}>
                    [{index}] {citation}
                  </div>
                ))}
              </div>
            ) : null}

            {report.scope_coverage ? (
              <p className="field-note">
                Scope coverage: {report.scope_coverage.covered_contracts}/
                {report.scope_coverage.total_repo_contracts} repo contracts (
                {report.scope_coverage.coverage_percent.toFixed(0)}%) referenced
                in the spec.
              </p>
            ) : null}
          </div>
        )}
      </div>
    </section>
  );
}
