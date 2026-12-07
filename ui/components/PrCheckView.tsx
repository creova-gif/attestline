"use client";

import type { DriftFinding, DriftReport } from "@/lib/types";

const SEV_MARK: Record<string, { mark: string; cls: string; label: string }> = {
  critical: { mark: "✗", cls: "prc-sev blocking", label: "BLOCKING" },
  high: { mark: "✗", cls: "prc-sev blocking", label: "BLOCKING" },
  medium: { mark: "~", cls: "prc-sev drift", label: "DRIFT" },
  low: { mark: "◌", cls: "prc-sev stale", label: "LOW" },
};

function sevOf(f: DriftFinding) {
  return SEV_MARK[f.severity] ?? SEV_MARK.low;
}

export default function PrCheckView({
  report,
  repoRoot,
  prdPath,
}: {
  report: DriftReport | null;
  repoRoot: string;
  prdPath: string;
}) {
  if (!report) {
    return (
      <section className="pane-spec" aria-labelledby="prcheck-heading">
        <div className="pane-head">
          <h2 id="prcheck-heading" className="sr-only">
            PR check preview
          </h2>
          <span className="tab on">PR check</span>
        </div>
        <div className="scroll">
          <p className="empty-note">
            Run a drift audit first — this previews the check-run Attestline posts
            to your PR.
          </p>
        </div>
      </section>
    );
  }

  const blocking = report.findings.filter(
    (f) => f.severity === "critical" || f.severity === "high",
  );
  const drift = report.findings.filter((f) => f.severity === "medium");
  const low = report.findings.filter((f) => f.severity === "low");
  const score = report.alignment_score.overall_score;
  const passed = blocking.length === 0;
  const topFindings = [...report.findings]
    .sort(
      (a, b) =>
        ({ critical: 0, high: 1, medium: 2, low: 3 })[a.severity] -
        ({ critical: 0, high: 1, medium: 2, low: 3 })[b.severity],
    )
    .slice(0, 6);

  return (
    <section className="pane-spec" aria-labelledby="prcheck-heading">
      <div className="pane-head">
        <h2 id="prcheck-heading" className="sr-only">
          PR check preview
        </h2>
        <span className="tab on">PR check</span>
        <span className="meta-right">
          {repoRoot} · {prdPath}
        </span>
      </div>

      <div className="scroll">
        <p className="prc-note mono">
          SURFACE: GITHUB PR CHECK RUN · PREVIEW OF WHAT ATTESTLINE POSTS
        </p>

        <div className="prc-pr">
          <div className="prc-pr-title">
            {prdPath} <span className="prc-pr-num">drift audit</span>
          </div>
          <div className="prc-pr-sub mono">
            {repoRoot} · {report.total_spec_contracts} spec contracts ·{" "}
            {report.total_citations_checked} citations checked
          </div>
        </div>

        <div className="prc-card">
          <div className="prc-card-head">
            <span className="prc-glyph" aria-hidden="true">
              ⊢
            </span>
            <div>
              <div className="prc-app">attestline / drift-gate</div>
              <div className="prc-app-sub mono">
                check run · {report.prd_path}
              </div>
            </div>
            <span className="prc-spacer" />
            <span className={`prc-verdict ${passed ? "pass" : "fail"}`}>
              {passed ? "✓ SUCCESS" : "✗ FAILURE"}
            </span>
          </div>

          <div className="prc-body">
            {passed ? (
              <div>
                No blocking drift — {report.matched_contracts}/
                {report.total_spec_contracts} spec contracts matched,{" "}
                {report.fabricated_citations_count} fabricated citations.
              </div>
            ) : (
              <div>
                Spec drift detected — merge blocked by policy: {blocking.length}{" "}
                blocking finding{blocking.length === 1 ? "" : "s"}.
              </div>
            )}
            <div className="prc-findings">
              {topFindings.map((f, i) => {
                const sev = sevOf(f);
                return (
                  <div key={i} className="prc-finding">
                    <span className={sev.cls}>
                      {sev.mark} {sev.label}
                    </span>{" "}
                    <span className="prc-f-ref mono">{f.spec_reference}</span>{" "}
                    — {f.message}
                    {f.code_citation ? (
                      <>
                        {" "}
                        <span className="mono prc-f-cite">{f.code_citation}</span>
                      </>
                    ) : null}
                  </div>
                );
              })}
              {report.findings.length > topFindings.length ? (
                <div className="prc-more mono">
                  + {report.findings.length - topFindings.length} more findings in
                  the workspace
                </div>
              ) : null}
            </div>
            <div className="prc-score mono">
              Alignment {score}/100 · gate requires 0 blocking findings
              {drift.length + low.length > 0
                ? ` · ${drift.length} drift · ${low.length} low`
                : ""}
            </div>
          </div>

          <div className="prc-foot">
            <span className="prc-link">View evidence in workspace →</span>
            <span className="prc-link mono">
              attestline audit {prdPath}
            </span>
            <span className="prc-spacer" />
            <span className="prc-foot-note mono">details · re-run</span>
          </div>
        </div>

        {!passed ? (
          <div className="prc-banner">
            <span className="prc-banner-mark" aria-hidden="true">
              ✗
            </span>
            <span>
              <strong>Merging is blocked.</strong> {blocking.length} blocking
              finding{blocking.length === 1 ? "" : "s"} must be resolved — fix
              the citation or update the spec to match the code.
            </span>
          </div>
        ) : (
          <div className="prc-banner ok">
            <span className="prc-banner-mark" aria-hidden="true">
              ✓
            </span>
            <span>
              <strong>Gate passing.</strong> No blocking findings — the check
              would report success on the PR.
            </span>
          </div>
        )}

        <div className="prc-statuses">
          <span className={`prc-status ${passed ? "pass" : "fail"}`}>
            {passed ? "✓" : "✗"} attestline / drift-gate
          </span>
          <span className="prc-status pass">
            ✓ {report.matched_contracts}/{report.total_spec_contracts} contracts
            matched
          </span>
          <span
            className={`prc-status ${report.fabricated_citations_count > 0 ? "fail" : "pass"}`}
          >
            {report.fabricated_citations_count > 0 ? "✗" : "✓"}{" "}
            {report.fabricated_citations_count} fabricated citations
          </span>
        </div>

        <p className="field-note">
          This is a preview rendered from your latest audit — the GitHub Action
          (<span className="mono">.github/actions/attestline-drift</span>) and{" "}
          <span className="mono">/v1/publish</span> post the real check run and
          PR comment when configured.
        </p>
      </div>
    </section>
  );
}
