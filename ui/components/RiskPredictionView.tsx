"use client";

import { useState } from "react";
import { ApiError, predictRisk } from "@/lib/api";
import type { RiskLevel, RiskPrediction, RiskTrend } from "@/lib/types";

const LEVEL_META: Record<RiskLevel, { cls: string; label: string }> = {
  low: { cls: "risk-level low", label: "LOW RISK" },
  medium: { cls: "risk-level medium", label: "MEDIUM RISK" },
  high: { cls: "risk-level high", label: "HIGH RISK" },
  critical: { cls: "risk-level critical", label: "CRITICAL RISK" },
};

const TREND_LABEL: Record<RiskTrend, string> = {
  improving: "IMPROVING",
  stable: "STABLE",
  worsening: "WORSENING",
  unknown: "NO HISTORY",
};

function scoreColor(score: number): string {
  if (score >= 75) return "var(--pmc-status-blocking)";
  if (score >= 50) return "var(--pmc-status-drift)";
  if (score >= 25) return "var(--pmc-status-drift)";
  return "var(--pmc-status-verified)";
}

export default function RiskPredictionView({
  repoRoot,
  prdPath,
  prdMarkdown,
}: {
  repoRoot: string;
  prdPath: string;
  prdMarkdown: string;
}) {
  const [pred, setPred] = useState<RiskPrediction | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const run = async () => {
    setBusy(true);
    setError(null);
    try {
      setPred(
        await predictRisk({
          prd_markdown: prdMarkdown,
          repo_root: repoRoot,
          prd_path: prdPath,
        }),
      );
    } catch (e) {
      setError(e instanceof ApiError ? e.message : String(e));
      setPred(null);
    } finally {
      setBusy(false);
    }
  };

  const level = pred ? LEVEL_META[pred.level] : null;

  return (
    <section className="pane-spec" aria-labelledby="risk-heading">
      <div className="pane-head">
        <div>
          <h2 id="risk-heading" className="sr-only">
            Risk prediction
          </h2>
          <div className="ver-eyebrow mono">Risk prediction · moat phase 4</div>
          <div className="ver-title">Will this spec survive contact with the repo?</div>
          <div className="ver-sub">
            Deterministic scoring over the live drift report — every point
            names its evidence — plus trend context and in-sample calibration
            replayed on your org&apos;s audit-run history.
          </div>
        </div>
        <button
          type="button"
          className="btn-primary"
          disabled={busy}
          onClick={() => void run()}
        >
          {busy ? "Scoring…" : pred ? "Re-score" : "Score risk"}
        </button>
      </div>

      {error ? <div className="ver-error">{error}</div> : null}

      {!pred && !busy ? (
        <div className="ver-idle">
          <p>
            Scores delivery risk 0–100 from evidence the drift engine already
            produces: critical/high/other findings, fabricated citations,
            contract match ratio, alignment score, BLOCKED status, and
            worsening trend vs your previous audit run.
          </p>
          <p className="ver-idle-note mono">
            Calibration replays the same rules over consecutive audit runs —
            reported as in-sample Brier + base rate, honestly labeled.
          </p>
        </div>
      ) : null}

      {pred && level ? (
        <>
          <div className="risk-hero">
            <div
              className="risk-gauge"
              style={{ ["--risk-color" as string]: scoreColor(pred.score) }}
            >
              <span className="risk-score">{pred.score}</span>
              <span className="risk-score-l mono">/ 100</span>
            </div>
            <div className="risk-hero-meta">
              <span className={level.cls}>{level.label}</span>
              <span className={`risk-trend ${pred.trend}`}>
                {TREND_LABEL[pred.trend]}
              </span>
              <div className="risk-prob mono">
                p(regression) ≈ {Math.round(pred.probability * 100)}%
              </div>
              <div className="risk-runs mono">
                {pred.runs_used} prior run{pred.runs_used === 1 ? "" : "s"} for
                this repo · {pred.prd_path}
              </div>
            </div>
          </div>

          <div className="dec-section mono">RISK FACTORS — every point is inspectable</div>
          {pred.factors.length === 0 ? (
            <div className="ver-empty">
              No risk factors fired — the live report is clean on every rule.
            </div>
          ) : (
            <div className="risk-factors">
              {pred.factors.map((f) => (
                <div key={f.name} className="risk-factor">
                  <span className="risk-factor-pts mono">+{f.points}</span>
                  <div>
                    <div className="risk-factor-name mono">{f.name}</div>
                    <div className="risk-factor-detail">{f.detail}</div>
                  </div>
                </div>
              ))}
            </div>
          )}

          <div className="dec-section mono">CALIBRATION — in-sample on your run history</div>
          <div className="risk-cal">
            <div className="risk-cal-stat">
              <span className="risk-cal-n">
                {pred.calibration.sample_size}
              </span>
              <span className="risk-cal-l mono">RUN PAIRS</span>
            </div>
            <div className="risk-cal-stat">
              <span className="risk-cal-n">
                {pred.calibration.regressions}
              </span>
              <span className="risk-cal-l mono">REGRESSED</span>
            </div>
            <div className="risk-cal-stat">
              <span className="risk-cal-n">
                {pred.calibration.sample_size > 0
                  ? `${Math.round(pred.calibration.base_rate * 100)}%`
                  : "—"}
              </span>
              <span className="risk-cal-l mono">BASE RATE</span>
            </div>
            <div className="risk-cal-stat">
              <span className="risk-cal-n">
                {pred.calibration.brier_score !== null
                  ? pred.calibration.brier_score.toFixed(3)
                  : "—"}
              </span>
              <span className="risk-cal-l mono">BRIER</span>
            </div>
          </div>
          <div className="risk-cal-note mono">{pred.calibration.note}</div>

          <div className="ver-foot mono">
            Engine {pred.engine}. A regression is defined as: score drop ≥ 5,
            findings growth ≥ 3, new fabricated citations, or a transition to
            BLOCKED. Outcome labels
            come only from your persisted audit-run history
            (ATTESTLINE_RUN_HISTORY) — no external signals, no fabricated
            confidence.
          </div>
        </>
      ) : null}
    </section>
  );
}
