"use client";

import { useCallback, useMemo, useState } from "react";
import { fixPrd } from "@/lib/api";
import type { FixPrdResult } from "@/lib/types";

const MAX_SHOWN_CHANGES = 50;

export default function RepairView({
  repoRoot,
  prdPath,
  prdMarkdown,
  onApplied,
}: {
  repoRoot: string;
  prdPath: string;
  prdMarkdown: string;
  onApplied: (markdown: string) => void;
}) {
  const [result, setResult] = useState<FixPrdResult | null>(null);
  const [busy, setBusy] = useState<"check" | "apply" | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [appliedNote, setAppliedNote] = useState<string | null>(null);

  const run = useCallback(
    async (apply: boolean) => {
      setBusy(apply ? "apply" : "check");
      setError(null);
      setAppliedNote(null);
      try {
        const next = await fixPrd({
          prd_markdown: prdMarkdown,
          repo_root: repoRoot,
          prd_path: prdPath,
          apply,
        });
        setResult(next);
        if (next.applied) {
          onApplied(next.updated_markdown);
          setAppliedNote(
            `applied ${next.fixed_citations_count} citation and ` +
              `${next.fixed_types_count} field-type repair(s) to ` +
              `${next.prd_path} — awaiting re-verification`,
          );
        }
      } catch (exc) {
        setError(exc instanceof Error ? exc.message : String(exc));
      } finally {
        setBusy(null);
      }
    },
    [prdMarkdown, repoRoot, prdPath, onApplied],
  );

  // fix_prd_markdown only rewrites lines in place — line counts match,
  // so differing indices pair each original line with its proposal.
  const changes = useMemo(() => {
    if (!result) return [];
    const before = prdMarkdown.split("\n");
    const after = result.updated_markdown.split("\n");
    const out: { line: number; before: string; after: string }[] = [];
    const n = Math.min(before.length, after.length);
    for (let i = 0; i < n; i += 1) {
      if (before[i] !== after[i]) {
        out.push({ line: i + 1, before: before[i], after: after[i] });
      }
    }
    return out;
  }, [result, prdMarkdown]);

  const totalFixes =
    (result?.fixed_citations_count ?? 0) + (result?.fixed_types_count ?? 0);

  return (
    <section className="pane-spec" aria-labelledby="repair-heading">
      <div className="pane-head">
        <h2 id="repair-heading" className="sr-only">
          Citation repair
        </h2>
        <span className="tab on">Citation repair</span>
        <span className="meta-right">
          dry-run first — nothing writes until you apply
        </span>
      </div>

      <div className="scroll">
        {error ? (
          <p className="error-banner" role="alert">
            {error}
          </p>
        ) : null}
        {appliedNote ? (
          <p className="empty-note" role="status">
            {appliedNote}
          </p>
        ) : null}

        {!result ? (
          <p className="empty-note">
            {busy === "check"
              ? "Indexing repo and scanning citations…"
              : "Check the spec buffer for stale citations and field " +
                "types the repo index can correct. The check never " +
                "writes anything."}
          </p>
        ) : totalFixes === 0 ? (
          <p className="empty-note">
            No repairs proposed — every citation and field type already
            matches the index.
          </p>
        ) : (
          <>
            <div className="score-strip">
              <span>{result.fixed_citations_count} citation fix(es)</span>
              <span>{result.fixed_types_count} field-type fix(es)</span>
              <span className="chip u">preview only</span>
            </div>

            <h3 className="section-title">
              Proposed changes ({changes.length} line
              {changes.length === 1 ? "" : "s"})
            </h3>
            {changes.slice(0, MAX_SHOWN_CHANGES).map((change) => (
              <div className="ev-card" key={change.line}>
                <div className="ev-head">
                  <span className="chip b">line {change.line}</span>
                </div>
                <pre className="mono-block">
                  {"- "}
                  {change.before}
                  {"\n"}
                  {"+ "}
                  {change.after}
                </pre>
              </div>
            ))}
            {changes.length > MAX_SHOWN_CHANGES ? (
              <p className="empty-note">
                …and {changes.length - MAX_SHOWN_CHANGES} more changed
                line(s) — apply writes the full proposal.
              </p>
            ) : null}

            <details>
              <summary className="empty-note">
                Full proposed markdown
              </summary>
              <pre className="mono-block">{result.updated_markdown}</pre>
            </details>
          </>
        )}

        <div>
          <button
            type="button"
            className="btn ghost"
            disabled={busy !== null}
            onClick={() => void run(false)}
          >
            {busy === "check" ? "Checking…" : "Check for repairs"}
          </button>
          {result && totalFixes > 0 && !result.applied ? (
            <button
              type="button"
              className="btn"
              disabled={busy !== null}
              onClick={() => void run(true)}
            >
              {busy === "apply"
                ? "Applying…"
                : `Apply ${totalFixes} repair(s)`}
            </button>
          ) : null}
        </div>
        {result && totalFixes > 0 ? (
          <p className="empty-note">
            Apply writes <span className="mono">{prdPath}</span> under{" "}
            <span className="mono">{repoRoot}</span> on the API server —
            the spec file, not just this buffer. Re-run an audit
            afterwards; repairs earn the verified tick only on a fresh
            check.
          </p>
        ) : null}
      </div>
    </section>
  );
}
