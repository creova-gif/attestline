"use client";

import type { CSSProperties } from "react";
import type { DriftFinding, DriftReport, SeverityLevel } from "@/lib/types";

const SEVERITY_ORDER: SeverityLevel[] = ["critical", "high", "medium", "low"];

function severityRank(severity: SeverityLevel): number {
  return SEVERITY_ORDER.indexOf(severity);
}

function scoreTone(score: number): "ok" | "warn" | "bad" {
  if (score >= 80) return "ok";
  if (score >= 60) return "warn";
  return "bad";
}

const TONE_COLOR = {
  ok: "var(--pmc-signal)",
  warn: "var(--pmc-amber)",
  bad: "var(--pmc-red-strong)",
} as const;

const SEVERITY_DOT: Record<SeverityLevel, string> = {
  critical: "var(--pmc-red-strong)",
  high: "var(--pmc-amber)",
  medium: "var(--pmc-amber)",
  low: "var(--pmc-steel)",
};

function headlineFor(score: number): string {
  if (score >= 80) return "Spec ↔ code aligned";
  if (score >= 60) return "Spec ↔ code drift is elevated";
  return "Spec ↔ code drift is critical";
}

function StatCard({
  label,
  value,
  tone,
}: {
  label: string;
  value: string;
  tone: keyof typeof TONE_COLOR | "steel";
}) {
  const color = tone === "steel" ? "var(--pmc-steel)" : TONE_COLOR[tone];
  return (
    <div className="dash-stat">
      <span className="dash-stat-label mono">{label}</span>
      <span className="dash-stat-value mono" style={{ color }}>
        {value}
      </span>
    </div>
  );
}

function FindingRow({
  finding,
  onOpen,
}: {
  finding: DriftFinding;
  onOpen: () => void;
}) {
  const fabricated = finding.category === "fabricated_citation";
  return (
    <button type="button" className="dash-finding" onClick={onOpen}>
      <span
        className="dash-finding-dot"
        style={{ background: SEVERITY_DOT[finding.severity] }}
      />
      <span className="dash-finding-req mono">
        {finding.spec_reference}
      </span>
      <span className="dash-finding-msg">{finding.message}</span>
      {finding.code_citation ? (
        <span
          className={`dash-finding-cite mono${
            fabricated || finding.severity === "critical"
              ? " bad"
              : " warn"
          }`}
        >
          {finding.code_citation}
        </span>
      ) : null}
    </button>
  );
}

export default function DashboardView({
  report,
  auditBusy,
  onRunAudit,
  onOpenFindings,
  onOpenSpec,
  repoRoot,
  prdPath,
}: {
  report: DriftReport | null;
  auditBusy: boolean;
  onRunAudit: () => void;
  onOpenFindings: () => void;
  onOpenSpec: () => void;
  repoRoot: string;
  prdPath: string;
}) {
  const score = report?.alignment_score.overall_score ?? null;
  const tone = score === null ? "warn" : scoreTone(score);
  const findings = report
    ? [...report.findings].sort(
        (a, b) => severityRank(a.severity) - severityRank(b.severity),
      )
    : [];
  const blocking = findings.filter((f) => f.severity === "critical").length;
  const drift = findings.length - blocking;
  const verifiedCitations = report
    ? Math.max(
        0,
        report.total_citations_checked - report.fabricated_citations_count,
      )
    : 0;
  const unverified = report
    ? Math.max(0, report.total_spec_contracts - report.matched_contracts)
    : 0;
  const coveragePct =
    report && report.total_spec_contracts > 0
      ? Math.round(
          (report.matched_contracts / report.total_spec_contracts) * 100,
        )
      : null;

  return (
    <section className="pane-spec" aria-labelledby="dashboard-heading">
      <div className="pane-head">
        <h2 id="dashboard-heading" className="sr-only">
          Workspace dashboard
        </h2>
        <span className="tab on">Dashboard</span>
        <span className="meta-right">
          {report ? report.prd_path : `${repoRoot} · ${prdPath}`}
        </span>
      </div>
      <div className="scroll">
        <div className="dash-grid">
          <div className="dash-col-main">
            <div className="dash-hero">
              <div
                className="dash-ring"
                style={
                  {
                    "--pct": score ?? 0,
                    "--ring": TONE_COLOR[tone],
                  } as CSSProperties
                }
                role="img"
                aria-label={
                  score === null
                    ? "No audit run yet"
                    : `Alignment score ${score} out of 100`
                }
              >
                <div className="dash-ring-in">
                  <span
                    className="dash-ring-num mono"
                    style={{ color: TONE_COLOR[tone] }}
                  >
                    {score ?? "—"}
                  </span>
                  <span className="dash-ring-cap mono">/100 alignment</span>
                </div>
              </div>
              <div className="dash-hero-body">
                <span className="dash-eyebrow mono">
                  SPECIFICATION ALIGNMENT · HEAD
                </span>
                <h3 className="dash-title">
                  {score === null
                    ? "No audit yet — run one to measure drift"
                    : headlineFor(score)}
                </h3>
                <p className="dash-meta mono">
                  {report
                    ? `${report.matched_contracts}/${report.total_spec_contracts} requirements verified · ${report.total_citations_checked} citations checked`
                    : "Index a repository and audit the spec to populate this board."}
                </p>
                {report ? (
                  <div className="dash-hero-chips">
                    {drift > 0 ? (
                      <span className="dash-chip warn mono">Δ DRIFT {drift}</span>
                    ) : null}
                    {blocking > 0 ? (
                      <span className="dash-chip bad mono">
                        × BLOCKING {blocking}
                      </span>
                    ) : null}
                    {report.fabricated_citations_count > 0 ? (
                      <span className="dash-chip bad mono">
                        {report.fabricated_citations_count} fabricated
                      </span>
                    ) : null}
                    <span className="dash-note mono">threshold ≥80</span>
                  </div>
                ) : null}
              </div>
            </div>

            <div className="dash-stats">
              <StatCard
                label="OPEN DRIFT FINDINGS"
                value={report ? String(findings.length) : "—"}
                tone="warn"
              />
              <StatCard
                label="BLOCKING"
                value={report ? String(blocking) : "—"}
                tone="bad"
              />
              <StatCard
                label="VERIFIED CITATIONS"
                value={report ? String(verifiedCitations) : "—"}
                tone="ok"
              />
              <StatCard
                label="UNVERIFIED REQ"
                value={report ? String(unverified) : "—"}
                tone="steel"
              />
            </div>
          </div>

          <div className="dash-col-side">
            <div className="dash-card">
              <span className="dash-eyebrow mono">QUICK ACTIONS</span>
              <button
                type="button"
                className="dash-action primary"
                disabled={auditBusy}
                onClick={onRunAudit}
              >
                {auditBusy ? "Auditing…" : "Run audit"}
                <span className="dash-action-sha mono">
                  {repoRoot === "." ? "workspace" : repoRoot}
                </span>
              </button>
              <button
                type="button"
                className="dash-action"
                onClick={onOpenSpec}
              >
                Open Living PRD
              </button>
              <span className="dash-note mono">
                audits run against the indexed repo head
              </span>
            </div>

            <div className="dash-card">
              <div className="dash-card-head">
                <span className="dash-eyebrow mono">REQ COVERAGE</span>
                <span className="dash-card-meta mono">
                  {report && coveragePct !== null
                    ? `${report.matched_contracts}/${report.total_spec_contracts}`
                    : "—"}
                </span>
              </div>
              {coveragePct !== null ? (
                <div
                  className="dash-bar"
                  role="progressbar"
                  aria-valuenow={coveragePct}
                  aria-valuemin={0}
                  aria-valuemax={100}
                  aria-label="Requirement coverage"
                >
                  <div
                    className="dash-bar-fill"
                    style={{
                      width: `${coveragePct}%`,
                      background: TONE_COLOR[tone],
                    }}
                  />
                </div>
              ) : (
                <div className="dash-bar" />
              )}
              <div className="dash-legend">
                <span className="mono">
                  <span className="dash-legend-mark ok">✓</span> verified
                </span>
                <span className="dash-legend-count mono" style={{ color: "var(--pmc-signal)" }}>
                  {report ? report.matched_contracts : "—"}
                </span>
              </div>
              <div className="dash-legend">
                <span className="mono">
                  <span className="dash-legend-mark warn">Δ</span> drift
                </span>
                <span className="dash-legend-count mono" style={{ color: "var(--pmc-amber)" }}>
                  {report ? drift : "—"}
                </span>
              </div>
              <div className="dash-legend">
                <span className="mono">
                  <span className="dash-legend-mark">—</span> unverified
                </span>
                <span className="dash-legend-count mono">
                  {report ? unverified : "—"}
                </span>
              </div>
              <div className="dash-card-foot mono">
                {report
                  ? `${repoRoot} · ${prdPath} · ${findings.length} open findings`
                  : "run an audit to populate coverage"}
              </div>
            </div>

            <div className="dash-card">
              <div className="dash-card-head">
                <span className="dash-eyebrow mono">OPEN DRIFT FINDINGS</span>
                {report ? (
                  <button
                    type="button"
                    className="dash-viewall mono"
                    onClick={onOpenFindings}
                  >
                    view all →
                  </button>
                ) : null}
              </div>
              {!report ? (
                <p className="empty-note">
                  Run an audit to check the spec against indexed contracts.
                </p>
              ) : findings.length === 0 ? (
                <p className="empty-note">
                  No drift findings — spec and code agree.
                </p>
              ) : (
                findings.slice(0, 5).map((finding, index) => (
                  <FindingRow
                    key={`${finding.spec_reference}-${index}`}
                    finding={finding}
                    onOpen={onOpenFindings}
                  />
                ))
              )}
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
