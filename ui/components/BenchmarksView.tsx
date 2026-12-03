"use client";

import { useCallback, useEffect, useState } from "react";
import {
  ApiError,
  getBenchmarks,
  setBenchmarkOptIn,
} from "@/lib/api";
import type { BenchmarkReport } from "@/lib/types";

const METRIC_LABELS: Record<string, string> = {
  avg_alignment_score: "Avg alignment score",
  avg_findings_per_run: "Avg findings / run",
  regression_rate: "Regression rate",
};

export default function BenchmarksView() {
  const [report, setReport] = useState<BenchmarkReport | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [toggleErr, setToggleErr] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    try {
      setReport(await getBenchmarks());
      setError(null);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : String(e));
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const toggle = async (optedIn: boolean) => {
    setBusy(true);
    setToggleErr(null);
    try {
      await setBenchmarkOptIn(optedIn);
      await refresh();
    } catch (e) {
      setToggleErr(e instanceof ApiError ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  const optedIn = report?.caller_opted_in === true;

  return (
    <section className="pane-spec" aria-labelledby="bm-heading">
      <div className="pane-head">
        <div>
          <h2 id="bm-heading" className="sr-only">
            Privacy-preserving benchmarks
          </h2>
          <div className="ver-eyebrow mono">Benchmarks · moat phase 8</div>
          <div className="ver-title">
            Cohort benchmarks, opt-in only, noise by design
          </div>
          <div className="ver-sub">
            Aggregate delivery metrics across organizations that explicitly
            consent. A k-anonymity floor withholds every number until enough
            orgs contribute, and each released value carries calibrated
            Laplace noise.
          </div>
        </div>
      </div>

      {error ? <div className="ver-error">{error}</div> : null}

      {report ? (
        <>
          {!report.configured ? (
            <div className="sched-cycle warn">
              {report.reason ||
                "Org registry or run history is not configured on this deployment."}
            </div>
          ) : null}

          <div className="bm-consent">
            <div className="bm-consent-text">
              <div className="bm-consent-title">
                {optedIn ? "Your org is opted in" : "Your org has not opted in"}
              </div>
              <div className="bm-consent-sub mono">
                {optedIn
                  ? "Your audit-run aggregates may contribute to cohort metrics once the k-anonymity floor is met. Only cohort means are ever released — never per-org rows."
                  : "Opt in to contribute anonymized aggregates (alignment score, findings per run, regression rate) to the cohort benchmark. Requires an org-admin credential."}
              </div>
            </div>
            <button
              type="button"
              className={optedIn ? "btn ghost" : "btn"}
              disabled={busy || report.caller_opted_in === null}
              onClick={() => void toggle(!optedIn)}
            >
              {busy
                ? "Saving…"
                : optedIn
                  ? "Opt out"
                  : "Opt in to benchmarks"}
            </button>
          </div>
          {toggleErr ? <div className="dec-error">{toggleErr}</div> : null}

          <div className="ver-stats">
            <div className="ver-stat">
              <div className="ver-stat-n mono">{report.opted_in_orgs}</div>
              <div className="ver-stat-l">opted in</div>
            </div>
            <div className="ver-stat">
              <div className="ver-stat-n mono">
                {report.contributing_orgs}
              </div>
              <div className="ver-stat-l">contributing</div>
            </div>
            <div className="ver-stat">
              <div className="ver-stat-n mono">{report.min_cohort}</div>
              <div className="ver-stat-l">k-anonymity floor</div>
            </div>
            <div className="ver-stat">
              <div className="ver-stat-n mono">ε={report.epsilon}</div>
              <div className="ver-stat-l">privacy budget</div>
            </div>
          </div>

          {report.released ? (
            <div className="bm-metrics">
              {Object.entries(report.metrics).map(([key, m]) => (
                <div key={key} className="bm-metric">
                  <div className="bm-metric-label">
                    {METRIC_LABELS[key] ?? key}
                  </div>
                  <div className="bm-metric-value mono">
                    {key === "regression_rate"
                      ? `${(m.value * 100).toFixed(1)}%`
                      : m.value.toFixed(1)}
                  </div>
                  <div className="bm-metric-meta mono">
                    ±{m.noise_scale.toFixed(1)} noise · sensitivity{" "}
                    {m.sensitivity.toFixed(2)} · {m.contributing_orgs} orgs
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <div className="sched-cycle">
              <strong>Aggregates withheld.</strong> {report.reason}
            </div>
          )}

          <div className="ver-foot mono">
            {report.note} Mechanism: {report.mechanism} noise, ε=
            {report.epsilon} per report. Orgs with no audit-run history do not
            count toward the floor.
          </div>
        </>
      ) : (
        <div className="ver-idle">
          <p>
            Benchmarks aggregate audit-run outcomes across opted-in
            organizations. Below the k-anonymity floor the API emits counts
            only — never values.
          </p>
        </div>
      )}
    </section>
  );
}
