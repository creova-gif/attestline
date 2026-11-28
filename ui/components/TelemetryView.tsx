"use client";

import { useCallback, useState } from "react";
import { verifyTelemetry } from "@/lib/api";
import type {
  TelemetryDriftStatus,
  TelemetryVerificationReport,
} from "@/lib/types";

const STATUS_TONE: Record<TelemetryDriftStatus, "v" | "d" | "u"> = {
  matched: "v",
  missing_in_samples: "d",
  missing_properties: "d",
  unindexed_event: "u",
};

const SAMPLE_EVENTS = `[
  { "event_name": "audit.completed", "properties": { "findings": 3 } }
]`;

export default function TelemetryView({ repoRoot }: { repoRoot: string }) {
  const [eventsText, setEventsText] = useState(SAMPLE_EVENTS);
  const [report, setReport] = useState<TelemetryVerificationReport | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const run = useCallback(async () => {
    setBusy(true);
    setError(null);
    try {
      const parsed = JSON.parse(eventsText) as unknown;
      if (!Array.isArray(parsed)) {
        throw new Error("Events must be a JSON array.");
      }
      setReport(
        await verifyTelemetry({
          repo_root: repoRoot,
          events: parsed as Record<string, unknown>[],
        }),
      );
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : String(exc));
    } finally {
      setBusy(false);
    }
  }, [eventsText, repoRoot]);

  return (
    <section className="pane-spec" aria-labelledby="telemetry-heading">
      <div className="pane-head">
        <h2 id="telemetry-heading" className="sr-only">
          Telemetry verification
        </h2>
        <span className="tab on">Telemetry verification</span>
        <span className="meta-right">observed samples vs code contracts</span>
      </div>

      <div className="scroll">
        <h3 className="section-title" style={{ marginTop: 0 }}>
          <label htmlFor="events-source">
            Observed events — JSON array
          </label>
        </h3>
        <textarea
          id="events-source"
          className="prd-source"
          value={eventsText}
          onChange={(event) => setEventsText(event.target.value)}
          spellCheck={false}
          rows={6}
        />
        <div className="form-row">
          <button
            type="button"
            className="btn"
            disabled={busy}
            onClick={() => void run()}
          >
            {busy ? "Verifying…" : "Verify telemetry"}
          </button>
        </div>

        {error ? (
          <p className="error-banner" role="alert">
            {error}
          </p>
        ) : null}

        {report ? (
          <>
            <div className="score-strip">
              <span>{report.total_code_events} code events</span>
              <span>{report.total_observed_events} observed</span>
              <span>{report.matched_events} matched</span>
            </div>

            {report.items.length === 0 ? (
              <p className="empty-note">
                No drift items — observed telemetry matches indexed contracts.
              </p>
            ) : (
              report.items.map((item) => (
                <div className="ev-card" key={`${item.event_name}-${item.citation}`}>
                  <div className="ev-head">
                    <span className={`chip ${STATUS_TONE[item.status]}`}>
                      {item.status.replace(/_/g, " ")}
                    </span>
                    <span className="mono">{item.event_name}</span>
                    <code className="cite">{item.citation}</code>
                  </div>
                  {item.missing_properties.length > 0 ||
                  item.extra_properties.length > 0 ? (
                    <div className="ev-body">
                      {item.missing_properties.length > 0 ? (
                        <span className="remediation">
                          missing props: {item.missing_properties.join(", ")}
                        </span>
                      ) : null}
                      {item.extra_properties.length > 0 ? (
                        <span className="remediation">
                          extra props: {item.extra_properties.join(", ")}
                        </span>
                      ) : null}
                    </div>
                  ) : null}
                </div>
              ))
            )}

            <h3 className="section-title">Report</h3>
            <pre className="mono-block">{report.markdown}</pre>
          </>
        ) : null}
      </div>
    </section>
  );
}
