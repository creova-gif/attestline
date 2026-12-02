"use client";

import { useCallback, useMemo, useState } from "react";
import { fixPrd, getRepoFile } from "@/lib/api";
import type { FixPrdResult } from "@/lib/types";

const MAX_SHOWN_CHANGES = 50;

const CITE_RE =
  /`?([A-Za-z0-9_./-]+\.(?:py|ts|tsx|js|jsx|mjs|go|rs|java|rb|php|cs|kt|swift)):(\d+)`?/g;

interface RepairChange {
  line: number;
  before: string;
  after: string;
  beforeCite: string | null;
  afterCite: string | null;
}

interface TrailEntry {
  id: number;
  kind: "applied" | "checked" | "note";
  text: string;
  at: string;
}

function extractCitation(line: string): string | null {
  CITE_RE.lastIndex = 0;
  const match = CITE_RE.exec(line);
  return match ? `${match[1]}:${match[2]}` : null;
}

function parseCitation(citation: string): { path: string; line: number } | null {
  const idx = citation.lastIndexOf(":");
  if (idx < 0) return null;
  const line = Number(citation.slice(idx + 1));
  if (!Number.isFinite(line)) return null;
  return { path: citation.slice(0, idx), line };
}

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
  const [expanded, setExpanded] = useState<number | null>(null);
  const [evidence, setEvidence] = useState<string | null>(null);
  const [trail, setTrail] = useState<TrailEntry[]>([]);
  const [trailSeq, setTrailSeq] = useState(0);

  const pushTrail = useCallback((kind: TrailEntry["kind"], text: string) => {
    setTrailSeq((seq) => {
      const next = seq + 1;
      setTrail((entries) => [
        {
          id: next,
          kind,
          text,
          at: new Date().toLocaleTimeString([], {
            hour: "2-digit",
            minute: "2-digit",
          }),
        },
        ...entries,
      ]);
      return next;
    });
  }, []);

  const run = useCallback(
    async (apply: boolean) => {
      setBusy(apply ? "apply" : "check");
      setError(null);
      setAppliedNote(null);
      setExpanded(null);
      setEvidence(null);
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
          pushTrail(
            "applied",
            `${next.fixed_citations_count + next.fixed_types_count} repairs applied to ${next.prd_path}`,
          );
        } else {
          pushTrail(
            "checked",
            `${next.fixed_citations_count + next.fixed_types_count} repairs proposed — dry run, no write`,
          );
        }
      } catch (exc) {
        setError(exc instanceof Error ? exc.message : String(exc));
      } finally {
        setBusy(null);
      }
    },
    [prdMarkdown, repoRoot, prdPath, onApplied, pushTrail],
  );

  // fix_prd_markdown only rewrites lines in place — line counts match,
  // so differing indices pair each original line with its proposal.
  const changes = useMemo<RepairChange[]>(() => {
    if (!result) return [];
    const before = prdMarkdown.split("\n");
    const after = result.updated_markdown.split("\n");
    const out: RepairChange[] = [];
    const n = Math.min(before.length, after.length);
    for (let i = 0; i < n; i += 1) {
      if (before[i] !== after[i]) {
        out.push({
          line: i + 1,
          before: before[i],
          after: after[i],
          beforeCite: extractCitation(before[i]),
          afterCite: extractCitation(after[i]),
        });
      }
    }
    return out;
  }, [result, prdMarkdown]);

  const totalFixes =
    (result?.fixed_citations_count ?? 0) + (result?.fixed_types_count ?? 0);

  const toggleEvidence = useCallback(
    async (line: number, citation: string | null) => {
      if (expanded === line) {
        setExpanded(null);
        setEvidence(null);
        return;
      }
      setExpanded(line);
      setEvidence(null);
      const parsed = citation ? parseCitation(citation) : null;
      if (!parsed) return;
      try {
        const res = await getRepoFile({
          repo_root: repoRoot,
          path: parsed.path,
        });
        const lines = res.content.split("\n");
        const start = Math.max(0, parsed.line - 4);
        const end = Math.min(lines.length, parsed.line + 3);
        setEvidence(
          lines
            .slice(start, end)
            .map((text, idx) => {
              const num = start + idx + 1;
              const marker = num === parsed.line ? "→" : " ";
              return `${marker} ${num}  ${text}`;
            })
            .join("\n"),
        );
      } catch {
        setEvidence(null);
      }
    },
    [expanded, repoRoot],
  );

  return (
    <section className="pane-spec" aria-labelledby="repair-heading">
      <div className="pane-head">
        <h2 id="repair-heading" className="sr-only">
          Citation repair
        </h2>
        <span className="tab on">Citation repair</span>
        <span className="meta-right">
          {result && totalFixes > 0
            ? `${totalFixes} repairs pending`
            : "stale citations vs repo index"}
        </span>
        <button
          type="button"
          className="btn"
          disabled={busy !== null}
          onClick={() => void run(false)}
        >
          {busy === "check" ? "Checking…" : "Run audit"}
        </button>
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

        <div className="rp-banner">
          <span className="rp-banner-mark">◈</span>
          <span>
            Repairs require approval — specs are never modified silently.
            Check proposes a diff; Apply writes{" "}
            <span className="mono">{prdPath}</span> and is audit-logged.
          </span>
        </div>

        {!result ? (
          <p className="empty-note">
            {busy === "check"
              ? "Indexing repo and scanning citations…"
              : "Run the audit to find stale citations and field types the repo index can correct."}
          </p>
        ) : totalFixes === 0 ? (
          <p className="empty-note">
            No repairs proposed — every citation and field type already
            matches the index.
          </p>
        ) : (
          <>
            <div className="rp-cards">
              {changes.slice(0, MAX_SHOWN_CHANGES).map((change) => {
                const citeChange =
                  change.beforeCite && change.afterCite
                    ? `${change.beforeCite} → ${change.afterCite}`
                    : change.afterCite ?? change.beforeCite;
                const isOpen = expanded === change.line;
                return (
                  <div
                    className={`rp-card${change.afterCite ? "" : " blocking"}`}
                    key={change.line}
                  >
                    <div className="rp-card-head">
                      <span
                        className={`rp-sev mono${change.afterCite ? "" : " bad"}`}
                      >
                        {change.afterCite ? "DRIFT" : "REVIEW"}
                      </span>
                      <span className="rp-card-title">
                        {citeChange
                          ? `citation ${citeChange}`
                          : `spec line ${change.line} — field type`}
                      </span>
                      <span className="rp-card-meta mono">
                        line {change.line}
                      </span>
                    </div>
                    <div className="rp-diff">
                      <div className="rp-diff-col">
                        <div className="mono rp-diff-label">Original</div>
                        <pre className="mono rp-diff-line old">
                          {change.before}
                        </pre>
                      </div>
                      <div className="rp-diff-col">
                        <div className="mono rp-diff-label">Proposed</div>
                        <pre className="mono rp-diff-line new">
                          {change.after}
                        </pre>
                      </div>
                    </div>
                    <div className="rp-card-actions">
                      {change.afterCite ? (
                        <button
                          type="button"
                          className="btn ghost"
                          onClick={() =>
                            void toggleEvidence(
                              change.line,
                              change.afterCite,
                            )
                          }
                        >
                          {isOpen ? "Hide evidence" : "View evidence"}
                        </button>
                      ) : null}
                      <span className="rp-card-note mono">
                        writes spec · audit-logged · approval required
                      </span>
                    </div>
                    {isOpen ? (
                      <pre className="mono rp-evidence">
                        {evidence ?? "loading index evidence…"}
                      </pre>
                    ) : null}
                  </div>
                );
              })}
            </div>
            {changes.length > MAX_SHOWN_CHANGES ? (
              <p className="empty-note">
                …and {changes.length - MAX_SHOWN_CHANGES} more changed
                line(s) — apply writes the full proposal.
              </p>
            ) : null}

            {trail.length > 0 ? (
              <div className="rp-trail">
                <div className="mono rp-trail-head">
                  Audit trail — this session
                </div>
                {trail.map((entry) => (
                  <div className="rp-trail-row" key={entry.id}>
                    <span
                      className={`rp-trail-mark mono${
                        entry.kind === "applied"
                          ? " ok"
                          : entry.kind === "checked"
                            ? " dim"
                            : ""
                      }`}
                    >
                      {entry.kind === "applied"
                        ? "✓ applied"
                        : entry.kind === "checked"
                          ? "◌ checked"
                          : "· note"}
                    </span>
                    <span className="rp-trail-text">{entry.text}</span>
                    <span className="rp-trail-time mono">{entry.at}</span>
                  </div>
                ))}
              </div>
            ) : null}
          </>
        )}

        <div className="form-row">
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
