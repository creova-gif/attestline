"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { getDashboard } from "@/lib/api";
import type { OrgDashboardSummary } from "@/lib/types";

export default function ReadinessView({
  repoRoot,
  prdPath,
}: {
  repoRoot: string;
  prdPath: string;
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

  const gates: { label: string; value: string; tone: "v" | "d" | "u" }[] =
    summary
      ? [
          {
            label: "Drift status",
            value: summary.status,
            tone: summary.status === "DONE" ? "v" : "d",
          },
          {
            label: "Alignment",
            value: `${summary.alignment_score}/100`,
            tone:
              summary.alignment_score >= 90
                ? "v"
                : summary.alignment_score >= 60
                  ? "d"
                  : "u",
          },
          {
            label: "Scope coverage",
            value: `${summary.scope_coverage_percent.toFixed(0)}%`,
            tone: summary.scope_coverage_percent >= 80 ? "v" : "d",
          },
          {
            label: "P0 edge cases",
            value: String(summary.p0_checklist_items),
            tone: summary.p0_checklist_items === 0 ? "v" : "d",
          },
          {
            label: "Feature flags",
            value: String(summary.feature_flags_count),
            tone: "u",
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
          <>
            <div className="score-strip">
              <span>
                {summary.models_count} models · {summary.routes_count} routes ·{" "}
                {summary.telemetry_count} telemetry · {summary.adrs_count} ADRs
              </span>
              <span className="mono">{summary.repo_root}</span>
            </div>

            {gates.map((gate) => (
              <div
                className={gate.tone === "d" ? "req drift" : "req"}
                key={gate.label}
              >
                <span className="rid">{gate.label}</span>
                <p>
                  <span className={`chip ${gate.tone}`}>{gate.value}</span>
                </p>
              </div>
            ))}

            <p className="field-note">
              Readiness is computed from the spec on disk ({prdPath}), not the
              editor buffer — save changes to the spec file to affect this view.
            </p>
          </>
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
