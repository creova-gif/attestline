"use client";

import { useCallback, useEffect, useState } from "react";
import { ApiError, getOnboarding } from "@/lib/api";
import type { OnboardingStatus } from "@/lib/types";

function StepRow({
  index,
  step,
}: {
  index: number;
  step: OnboardingStatus["steps"][number];
}) {
  return (
    <li className={`onb-step${step.done ? " done" : ""}`}>
      <span className="onb-num mono" aria-hidden="true">
        {step.done ? "✓" : String(index + 1).padStart(2, "0")}
      </span>
      <div className="onb-body">
        <p className="onb-label">{step.label}</p>
        {step.detail ? <p className="onb-detail mono">{step.detail}</p> : null}
        {!step.done && step.command ? (
          <p className="onb-cmd mono">
            <span className="term-prompt">$</span> {step.command}
          </p>
        ) : null}
      </div>
      <span className={`chip ${step.done ? "v" : ""}`.trim()}>
        {step.done ? "done" : "next"}
      </span>
    </li>
  );
}

export default function OnboardingView({ active }: { active: boolean }) {
  const [status, setStatus] = useState<OnboardingStatus | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setStatus(await getOnboarding());
    } catch (exc) {
      if (!(exc instanceof ApiError && exc.status === 401)) {
        setError(exc instanceof Error ? exc.message : String(exc));
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (active) void load();
  }, [active, load]);

  const pct =
    status && status.total > 0
      ? Math.round((status.complete / status.total) * 100)
      : 0;

  return (
    <section className="pane-spec" aria-labelledby="onboarding-heading">
      <div className="pane-head">
        <h2 id="onboarding-heading" className="sr-only">
          Onboarding
        </h2>
        <span className="tab on">Getting started</span>
        <span className="meta-right">
          {status ? `${status.complete}/${status.total} complete` : ""}
        </span>
      </div>

      <div className="scroll onb-scroll">
        {error ? (
          <p className="error-banner" role="alert">
            {error}
          </p>
        ) : null}

        {status ? (
          <div className="onb-card">
            <div className="onb-head">
              <p className="onb-eyebrow mono">
                GETTING STARTED · {status.org_id.toUpperCase()}
              </p>
              <h2 className="onb-title">
                Your evidence chain,{" "}
                <span className="signal">end to end.</span>
              </h2>
              <p className="onb-sub">
                Every step is computed from real artifacts in your org —
                nothing asserted that isn&apos;t there.
              </p>
            </div>

            <div
              className="onb-progress"
              role="progressbar"
              aria-valuenow={pct}
              aria-valuemin={0}
              aria-valuemax={100}
              aria-label="Onboarding progress"
            >
              <div
                className="onb-progress-fill"
                style={{ width: `${pct}%` }}
              />
            </div>
            <div className="onb-progress-meta mono">
              <span>
                {status.complete === status.total
                  ? "All steps complete — your org's evidence chain is live."
                  : `next — ${status.next_step ?? "—"}`}
              </span>
              <span className="signal">{pct}%</span>
            </div>

            <ol className="onb-list">
              {status.steps.map((step, i) => (
                <StepRow key={step.key} index={i} step={step} />
              ))}
            </ol>
          </div>
        ) : (
          <p className="field-note">
            {loading ? "Loading onboarding status…" : "No data yet."}
          </p>
        )}
      </div>
    </section>
  );
}
