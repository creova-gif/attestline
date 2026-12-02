"use client";

import { useCallback, useMemo, useState } from "react";
import { getRepoFile, runFlagAudit } from "@/lib/api";
import type { FlagAuditReport } from "@/lib/types";

function parseCitation(citation: string): { path: string; line: number } | null {
  const match = citation.match(/^(.*):(\d+)$/);
  if (!match) return null;
  return { path: match[1], line: Number(match[2]) };
}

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
  const [expanded, setExpanded] = useState<string | null>(null);
  const [sourceLine, setSourceLine] = useState<string | null>(null);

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

  const toggleRow = useCallback(
    async (key: string, citation: string | null) => {
      if (expanded === key) {
        setExpanded(null);
        setSourceLine(null);
        return;
      }
      setExpanded(key);
      setSourceLine(null);
      const parsed = citation ? parseCitation(citation) : null;
      if (!parsed) return;
      try {
        const res = await getRepoFile({
          repo_root: repoRoot,
          path: parsed.path,
        });
        const lines = res.content.split("\n");
        setSourceLine(lines[parsed.line - 1]?.trim() ?? null);
      } catch {
        setSourceLine(null);
      }
    },
    [expanded, repoRoot],
  );

  const sources = useMemo(() => {
    if (!report) return [];
    const byFile = new Map<
      string,
      { flags: string[]; undocumented: number }
    >();
    for (const row of report.flags) {
      const path = row.citation.replace(/:\d+$/, "");
      const entry = byFile.get(path) ?? { flags: [], undocumented: 0 };
      entry.flags.push(row.flag_key);
      if (!row.declared_in_prd) entry.undocumented += 1;
      byFile.set(path, entry);
    }
    return [...byFile.entries()].sort(([a], [b]) => a.localeCompare(b));
  }, [report]);

  const declared = report?.flags.filter((f) => f.declared_in_prd).length ?? 0;
  const undocumented =
    report?.flags.filter((f) => !f.declared_in_prd).length ?? 0;
  const missing = report?.missing_prd_flags.length ?? 0;

  return (
    <section className="pane-spec" aria-labelledby="flags-heading">
      <div className="pane-head">
        <h2 id="flags-heading" className="sr-only">
          Feature flag verification
        </h2>
        <span className="tab on">Flag audit</span>
        <span className="meta-right">
          {report
            ? `${report.total_repo_flags} call sites · ${declared} declared · ${undocumented} undocumented · ${missing} missing`
            : "spec flags vs repo call sites"}
        </span>
        <button
          type="button"
          className="btn"
          disabled={busy}
          onClick={() => void run()}
        >
          {busy ? "Auditing…" : report ? "Re-run audit" : "Run audit"}
        </button>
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
            <div className="fa-table">
              <div className="fa-row fa-head mono">
                <span className="fa-flag">Flag</span>
                <span className="fa-provider">Provider</span>
                <span className="fa-observed">Observed definition</span>
                <span className="fa-spec">Spec</span>
                <span className="fa-status">Status</span>
              </div>

              {report.flags.map((row) => {
                const key = `repo:${row.citation}:${row.flag_key}`;
                const isOpen = expanded === key;
                return (
                  <div key={key}>
                    <button
                      type="button"
                      className={`fa-row${row.declared_in_prd ? "" : " drift"}`}
                      onClick={() =>
                        void toggleRow(key, row.citation)
                      }
                    >
                      <span className="fa-flag mono">{row.flag_key}</span>
                      <span className="fa-provider">
                        <span className="cxe-chip mono">
                          {row.provider.toUpperCase()}
                        </span>
                      </span>
                      <span className="fa-observed mono">{row.citation}</span>
                      <span
                        className={`fa-spec mono${row.declared_in_prd ? "" : " warn"}`}
                      >
                        {row.declared_in_prd ? "DECLARED" : "UNDOCUMENTED"}
                      </span>
                      <span
                        className={`fa-status mono${row.declared_in_prd ? " ok" : " warn"}`}
                      >
                        {row.declared_in_prd ? "✓ DECLARED" : "Δ UNDOCUMENTED"}
                      </span>
                    </button>
                    {isOpen ? (
                      <div className="fa-expand mono">
                        {sourceLine ? (
                          <span className="fa-expand-line">{sourceLine}</span>
                        ) : (
                          <span className="fa-expand-line dim">
                            source line unavailable
                          </span>
                        )}
                      </div>
                    ) : null}
                  </div>
                );
              })}

              {report.missing_prd_flags.map((flag) => {
                const key = `prd:${flag}`;
                const isOpen = expanded === key;
                return (
                  <div key={key}>
                    <button
                      type="button"
                      className="fa-row missing"
                      onClick={() => void toggleRow(key, null)}
                    >
                      <span className="fa-flag mono">{flag}</span>
                      <span className="fa-provider mono dim">—</span>
                      <span className="fa-observed mono dim">
                        not found in repo
                      </span>
                      <span className="fa-spec mono">DECLARED</span>
                      <span className="fa-status mono bad">
                        × NOT IN REPO
                      </span>
                    </button>
                    {isOpen ? (
                      <div className="fa-expand mono">
                        <span className="fa-expand-line dim">
                          Spec declares this flag but no call site was
                          indexed.
                        </span>
                      </div>
                    ) : null}
                  </div>
                );
              })}
            </div>

            {undocumented + missing + (report.rollback_ready ? 0 : 1) > 0 ? (
              <div className="fa-findings">
                <div className="mono fa-findings-head">
                  Open findings —{" "}
                  {undocumented + missing + (report.rollback_ready ? 0 : 1)}
                </div>
                <div className="fa-finding-grid">
                  {undocumented > 0 ? (
                    <div className="fa-finding drift">
                      <div className="fa-finding-head">
                        <span className="fa-sev mono">Δ DRIFT</span>
                        <span className="fa-finding-title">
                          {undocumented} undocumented flag
                          {undocumented === 1 ? "" : "s"}
                        </span>
                      </div>
                      <p className="fa-finding-body">
                        Repo call sites the spec does not document — each row
                        above marked UNDOCUMENTED.
                      </p>
                    </div>
                  ) : null}
                  {missing > 0 ? (
                    <div className="fa-finding blocking">
                      <div className="fa-finding-head">
                        <span className="fa-sev mono bad">× MISSING</span>
                        <span className="fa-finding-title">
                          {missing} spec flag{missing === 1 ? "" : "s"} not in
                          code
                        </span>
                      </div>
                      <p className="fa-finding-body">
                        The spec declares flags with no indexed call site —
                        spec and code have diverged.
                      </p>
                    </div>
                  ) : null}
                  {!report.rollback_ready ? (
                    <div className="fa-finding blocking">
                      <div className="fa-finding-head">
                        <span className="fa-sev mono bad">× ROLLBACK</span>
                        <span className="fa-finding-title">
                          No rollback documented
                        </span>
                      </div>
                      <p className="fa-finding-body">
                        No rollback plan or kill-switch section detected in the
                        spec.
                      </p>
                    </div>
                  ) : null}
                </div>
              </div>
            ) : null}

            {sources.length > 0 ? (
              <div className="fa-sources">
                <div className="mono fa-findings-head">
                  Definition sources — {sources.length} file
                  {sources.length === 1 ? "" : "s"}
                </div>
                {sources.map(([path, entry]) => (
                  <div key={path} className="fa-source-row">
                    <span className="mono fa-source-path">{path}</span>
                    <span className="fa-source-flags">
                      {entry.flags.join(" · ")}
                    </span>
                    {entry.undocumented > 0 ? (
                      <span className="mono fa-source-warn">
                        Δ {entry.undocumented} undocumented
                      </span>
                    ) : null}
                    <span className="mono fa-source-count">
                      {entry.flags.length} def
                      {entry.flags.length === 1 ? "" : "s"}
                    </span>
                  </div>
                ))}
              </div>
            ) : null}

            <div className="fa-foot mono">
              <span>{report.total_repo_flags} flag call sites</span>
              <span className="ok">✓ {declared} declared</span>
              {undocumented > 0 ? (
                <span className="warn">Δ {undocumented} undocumented</span>
              ) : null}
              {missing > 0 ? (
                <span className="bad">× {missing} missing</span>
              ) : null}
              <span className={report.rollback_ready ? "ok" : "bad"}>
                {report.rollback_ready ? "✓ rollback" : "× no rollback"}
              </span>
            </div>
          </>
        )}
      </div>
    </section>
  );
}
