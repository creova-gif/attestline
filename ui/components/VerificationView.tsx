"use client";

import { useState } from "react";
import { ApiError, verifyProgress } from "@/lib/api";
import type { ProgressClaim, ProgressReport, ProgressVerdict } from "@/lib/types";

const VERDICT_META: Record<
  ProgressVerdict,
  { cls: string; label: string }
> = {
  demonstrated: { cls: "verdict ok", label: "✓ DEMONSTRATED" },
  claimed_only: { cls: "verdict dim", label: "○ CLAIMED ONLY" },
  contradicted: { cls: "verdict bad", label: "× CONTRADICTED" },
};

const CITE_ICON: Record<string, string> = {
  verified: "✓",
  "no-route": "Δ",
  unverified: "○",
};

function verdictOrder(v: ProgressVerdict): number {
  switch (v) {
    case "contradicted":
      return 0;
    case "claimed_only":
      return 1;
    case "demonstrated":
      return 2;
    default: {
      const _exhaustive: never = v;
      return _exhaustive;
    }
  }
}

function ClaimCard({ claim }: { claim: ProgressClaim }) {
  const meta = VERDICT_META[claim.verdict];
  return (
    <div className={`ver-claim ${claim.verdict}`}>
      <div className="ver-claim-head">
        <span className={meta.cls}>{meta.label}</span>
        <span className="ver-claim-src mono">
          {claim.source === "spec" ? "SPEC" : "ARTIFACT"}
        </span>
        <span className="ver-claim-ref mono">{claim.ref}</span>
        {claim.marker ? (
          <span className="ver-claim-marker mono">“{claim.marker}”</span>
        ) : null}
      </div>
      <p className="ver-claim-text">{claim.text}</p>
      {claim.citations.length > 0 ? (
        <ul className="ver-cites">
          {claim.citations.map((c, i) => (
            <li key={`${c.cite}-${i}`} className={`ver-cite ${c.state}`}>
              <span className="ver-cite-icon" aria-hidden="true">
                {CITE_ICON[c.state] ?? "○"}
              </span>
              <code className="ver-cite-ref mono">{c.cite}</code>
              <span className="ver-cite-detail">{c.detail}</span>
            </li>
          ))}
        </ul>
      ) : (
        <p className="ver-claim-nocite">
          No citations — this claim cannot be checked against the index.
        </p>
      )}
      <p className="ver-claim-reason">{claim.reason}</p>
    </div>
  );
}

export default function VerificationView({
  repoRoot,
  prdPath,
  prdMarkdown,
}: {
  repoRoot: string;
  prdPath: string;
  prdMarkdown: string;
}) {
  const [report, setReport] = useState<ProgressReport | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const run = async () => {
    setBusy(true);
    setError(null);
    try {
      setReport(
        await verifyProgress({
          prd_markdown: prdMarkdown,
          repo_root: repoRoot,
          prd_path: prdPath,
        }),
      );
    } catch (e) {
      setError(e instanceof ApiError ? e.message : String(e));
      setReport(null);
    } finally {
      setBusy(false);
    }
  };

  const sorted = report
    ? [...report.claims].sort(
        (a, b) => verdictOrder(a.verdict) - verdictOrder(b.verdict),
      )
    : [];

  return (
    <section className="pane-spec" aria-labelledby="ver-heading">
      <div className="pane-head">
        <div>
          <h2 id="ver-heading" className="sr-only">
            Progress verification
          </h2>
          <div className="ver-eyebrow mono">Verification · moat phase 1</div>
          <div className="ver-title">Reported vs demonstrable progress</div>
          <div className="ver-sub">
            Every “done / shipped / implemented” claim in the spec and in
            requirement artifacts is checked against the repository index —
            demonstrated means its citations actually resolve.
          </div>
        </div>
        <button
          type="button"
          className="btn-primary"
          onClick={() => void run()}
          disabled={busy}
        >
          {busy ? "Verifying…" : report ? "Re-verify" : "Verify progress"}
        </button>
      </div>

      {error ? <div className="ver-error">{error}</div> : null}

      {report ? (
        <>
          <div className="ver-stats">
            <div className="ver-stat">
              <span className="ver-stat-n">{report.claims_total}</span>
              <span className="ver-stat-l mono">CLAIMS</span>
            </div>
            <div className="ver-stat ok">
              <span className="ver-stat-n">{report.demonstrated}</span>
              <span className="ver-stat-l mono">DEMONSTRATED</span>
            </div>
            <div className="ver-stat dim">
              <span className="ver-stat-n">{report.claimed_only}</span>
              <span className="ver-stat-l mono">CLAIMED ONLY</span>
            </div>
            <div className="ver-stat bad">
              <span className="ver-stat-n">{report.contradicted}</span>
              <span className="ver-stat-l mono">CONTRADICTED</span>
            </div>
          </div>
          <div className="ver-scan mono">
            scanned {report.spec_bullets_scanned} spec bullets ·{" "}
            {report.artifact_claims_scanned} artifact claims · engine{" "}
            {report.engine} · repo {report.repo_root}
          </div>

          {sorted.length === 0 ? (
            <div className="ver-empty">
              No completion claims found. The detector looks for done /
              shipped / implemented / released / verified language in spec
              bullets and requirement/roadmap artifact statuses.
            </div>
          ) : (
            <div className="ver-list">
              {sorted.map((c) => (
                <ClaimCard key={`${c.source}-${c.claim_id}`} claim={c} />
              ))}
            </div>
          )}

          <div className="ver-foot mono">
            Deterministic checks only — citations resolve against the indexed
            RepoMap (files, routes, contracts). No model calls, no confidence
            scores. “Claimed only” means unverifiable, not false; “contradicted”
            means cited evidence does not exist in the index.
          </div>
        </>
      ) : (
        <div className="ver-idle">
          <p>
            Attestline does not take progress reports at face value. This check
            finds assertions of completed work and tries to falsify them:
          </p>
          <ul>
            <li>
              <strong>Demonstrated</strong> — every citation resolves to an
              indexed file or route.
            </li>
            <li>
              <strong>Claimed only</strong> — no checkable citation; the claim
              rests on the author’s word.
            </li>
            <li>
              <strong>Contradicted</strong> — cited evidence does not exist in
              the index.
            </li>
          </ul>
          <p className="ver-idle-note mono">
            Sources: spec bullets under headings ({prdPath}) + requirement /
            roadmap_item artifacts with done-style statuses or completion
            language. Scoped to {repoRoot}.
          </p>
        </div>
      )}
    </section>
  );
}
