"use client";

import { useCallback, useState } from "react";
import { runFlagAudit } from "@/lib/api";
import type { FlagAuditReport } from "@/lib/types";

export default function FlagsView({
  repoRoot,
  prdMarkdown,
}: {
  repoRoot: string;
  prdMarkdown: string;
}) {
  const [report, setReport] = useState<FlagAuditReport | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const run = useCallback(async () => {
    setBusy(true);
    setError(null);
    try {
      setReport(
        await runFlagAudit({ prd_markdown: prdMarkdown, repo_root: repoRoot }),
      );
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : String(exc));
    } finally {
      setBusy(false);
    }
  }, [prdMarkdown, repoRoot]);

  const groups: {
    title: string;
    tone: "v" | "b" | "u";
    flags: string[];
    note: string;
  }[] = report
    ? [
        {
          title: `referenced in spec (${report.referenced_flags.length})`,
          tone: "v",
          flags: report.referenced_flags,
          note: "flag keys found in both spec and code",
        },
        {
          title: `in spec, not in code (${report.missing_prd_flags.length})`,
          tone: "b",
          flags: report.missing_prd_flags,
          note: "spec cites flags that do not exist in the repo",
        },
        {
          title: `in code, not in spec (${report.undocumented_repo_flags.length})`,
          tone: "u",
          flags: report.undocumented_repo_flags,
          note: "repo flags the spec does not document",
        },
      ]
    : [];

  return (
    <section className="pane-spec" aria-labelledby="flags-heading">
      <div className="pane-head">
        <h2 id="flags-heading" className="sr-only">
          Feature flag verification
        </h2>
        <span className="tab on">Flag verification</span>
        <span className="meta-right">spec flags vs repo call sites</span>
      </div>

      <div className="scroll">
        {error ? (
          <p className="error-banner" role="alert">
            {error}
          </p>
        ) : null}

        {!report ? (
          <p className="empty-note">
            {busy
              ? "Scanning repo for flag call sites…"
              : "Run the flag audit to compare spec-declared flags against code."}
          </p>
        ) : (
          <>
            <div className="score-strip">
              <span>{report.total_repo_flags} flag call sites in repo</span>
              <span
                className={`chip ${report.rollback_ready ? "v" : "b"}`}
              >
                {report.rollback_ready
                  ? "rollback documented"
                  : "no rollback section"}
              </span>
            </div>

            {groups.map((group) => (
              <div key={group.title}>
                <h3 className="section-title">{group.title}</h3>
                {group.flags.length === 0 ? (
                  <p className="empty-note">none</p>
                ) : (
                  group.flags.map((flag) => (
                    <div className="ev-card" key={flag}>
                      <div className="ev-head">
                        <span className={`chip ${group.tone}`}>
                          {group.tone === "v"
                            ? "verified"
                            : group.tone === "b"
                              ? "missing"
                              : "undocumented"}
                        </span>
                        <span className="mono">{flag}</span>
                      </div>
                    </div>
                  ))
                )}
              </div>
            ))}

            <h3 className="section-title">Report</h3>
            <pre className="mono-block">{report.markdown}</pre>
          </>
        )}

        <button
          type="button"
          className="btn ghost"
          disabled={busy}
          onClick={() => void run()}
        >
          {busy ? "Auditing…" : "Run flag audit"}
        </button>
      </div>
    </section>
  );
}
