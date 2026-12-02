"use client";

import { useCallback, useEffect, useRef, useState, type CSSProperties } from "react";
import { getDashboard } from "@/lib/api";
import type { DriftReport, OrgDashboardSummary } from "@/lib/types";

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

export default function ReadinessView({
  repoRoot,
  prdPath,
  report,
  onOpenPublish,
}: {
  repoRoot: string;
  prdPath: string;
  report: DriftReport | null;
  onOpenPublish?: () => void;
}) {
  const [summary, setSummary] = useState<OrgDashboardSummary | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const latestRequest = useRef(0);

  const load = useCallback(async () => {
    const requestId = ++latestRequest.current;
    setBusy(true);
    setError(null);
    try {
      const next = await getDashboard({
        repo_root: repoRoot,
        prd_path: prdPath,
      });
      if (requestId === latestRequest.current) setSummary(next);
    } catch (exc) {
      if (requestId === latestRequest.current) {
        setError(exc instanceof Error ? exc.message : String(exc));
      }
    } finally {
      if (requestId === latestRequest.current) setBusy(false);
    }
  }, [repoRoot, prdPath]);

  useEffect(() => {
    void load();
  }, [load]);

  const blocking =
    report?.findings.filter((f) => f.severity === "critical").length ?? null;
  const score = summary?.alignment_score ?? null;
  const tone = score === null ? "warn" : scoreTone(score);
  const coverageOk =
    summary !== null && summary.scope_coverage_percent >= 80;
  const p0Ok = summary !== null && summary.p0_checklist_items === 0;
  const shipBlocked = blocking === null ? null : blocking > 0;

  const gates: { label: string; detail: string; pass: boolean | null }[] =
    summary
      ? [
          {
            label: "blocking findings must be 0",
            detail:
              blocking === null
                ? "run an audit to count"
                : `${blocking} blocking`,
            pass: blocking === null ? null : blocking === 0,
          },
          {
            label: "coverage ≥80%",
            detail: `${summary.scope_coverage_percent.toFixed(0)}% scope coverage`,
            pass: coverageOk,
          },
          {
            label: "no P0 edge cases open",
            detail: `${summary.p0_checklist_items} P0 items`,
            pass: p0Ok,
          },
        ]
      : [];

  return (
    <section className="pane-spec" aria-labelledby="readiness-heading">
      <div className="pane-head">
        <h2 id="readiness-heading" className="sr-only">
          Release readiness
        </h2>
        <span className="tab on">Readiness</span>
        <span className="meta-right">
          spec read from disk · {prdPath}
        </span>
      </div>

      <div className="scroll">
        {error ? (
          <p className="error-banner" role="alert">
            {error}
          </p>
        ) : null}

        {!summary ? (
          <p className="empty-note">
            {busy ? "Computing readiness…" : "No readiness data yet."}
          </p>
        ) : (
          <div className="ready-grid">
            <div className="dash-card ready-ship">
              <div
                className="dash-ring ready-ring"
                style={
                  {
                    "--pct": score ?? 0,
                    "--ring": TONE_COLOR[tone],
                  } as CSSProperties
                }
                role="img"
                aria-label={
                  score === null
                    ? "No readiness score"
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
              {shipBlocked === true ? (
                <p className="ready-ship-chip bad mono">
                  SHIP BLOCKED · {blocking} BLOCKING
                </p>
              ) : shipBlocked === false ? (
                <p className="ready-ship-chip ok mono">READY TO SHIP</p>
              ) : (
                <p className="ready-ship-chip mono">NO AUDIT YET</p>
              )}
              <button
                type="button"
                className="dash-action primary"
                disabled={shipBlocked !== false || !onOpenPublish}
                onClick={onOpenPublish}
              >
                Ship release
              </button>
              <p className="field-note">
                {shipBlocked === false
                  ? "All gates pass — continue to publish."
                  : "Ship stays disabled until blocking findings reach 0."}
              </p>
              <div className="score-strip">
                <span>
                  {summary.models_count} models · {summary.routes_count}{" "}
                  routes · {summary.telemetry_count} telemetry ·{" "}
                  {summary.adrs_count} ADRs
                </span>
                <span className="mono">{summary.repo_root}</span>
              </div>
            </div>

            <div className="dash-col-side">
              <div className="dash-card">
                <span className="dash-eyebrow mono">
                  SCOPE COVERAGE
                </span>
                <div
                  className="dash-bar"
                  role="progressbar"
                  aria-valuenow={Math.round(summary.scope_coverage_percent)}
                  aria-valuemin={0}
                  aria-valuemax={100}
                  aria-label="Scope coverage percent"
                >
                  <div
                    className="dash-bar-fill"
                    style={{
                      width: `${Math.min(100, summary.scope_coverage_percent)}%`,
                      background: coverageOk
                        ? "var(--pmc-signal)"
                        : "var(--pmc-amber)",
                    }}
                  />
                </div>
                <div className="dash-legend">
                  <span className="mono">repo contracts covered</span>
                  <span className="dash-legend-count mono">
                    {summary.scope_coverage_percent.toFixed(0)}%
                  </span>
                </div>
                <p className="field-note">
                  Indexed inventory: {summary.models_count} models,{" "}
                  {summary.routes_count} routes, {summary.telemetry_count}{" "}
                  telemetry signals, {summary.adrs_count} ADRs,{" "}
                  {summary.feature_flags_count} feature flags.
                </p>
              </div>

              <div className="dash-card">
                <span className="dash-eyebrow mono">GATE RULES</span>
                {gates.map((gate) => (
                  <div className="ready-gate" key={gate.label}>
                    <span
                      className={`ready-gate-mark mono ${
                        gate.pass === null
                          ? ""
                          : gate.pass
                            ? "ok"
                            : "bad"
                      }`}
                    >
                      {gate.pass === null ? "◌" : gate.pass ? "✓" : "✗"}
                    </span>
                    <span className="ready-gate-body">
                      <span className="ready-gate-label">{gate.label}</span>
                      <span className="field-note">{gate.detail}</span>
                    </span>
                  </div>
                ))}
                <p className="field-note">
                  Readiness is computed from the spec on disk ({prdPath}), not
                  the editor buffer — save changes to the spec file to affect
                  this view.
                </p>
              </div>
            </div>
          </div>
        )}

        <button
          type="button"
          className="btn ghost"
          disabled={busy}
          onClick={() => void load()}
        >
          {busy ? "Refreshing…" : "Refresh readiness"}
        </button>
      </div>
    </section>
  );
}
