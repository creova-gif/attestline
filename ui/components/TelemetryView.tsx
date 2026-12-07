"use client";

import { useCallback, useState } from "react";
import { getRepoFile, runTelemetryAudit, verifyTelemetry } from "@/lib/api";
import type {
  TelemetryAuditReport,
  TelemetryAuditStatus,
  TelemetryDriftStatus,
  TelemetryVerificationReport,
} from "@/lib/types";

const STATUS_META: Record<
  TelemetryAuditStatus,
  { label: string; tone: "ok" | "warn" | "bad" | "dim"; row: string }
> = {
  aligned: { label: "✓ ALIGNED", tone: "ok", row: "" },
  mismatch: { label: "Δ MISMATCH", tone: "warn", row: "drift" },
  missing: { label: "× MISSING", tone: "bad", row: "missing" },
  undocumented: { label: "◌ UNDOCUMENTED", tone: "dim", row: "" },
};

const SAMPLE_TONE: Record<TelemetryDriftStatus, "v" | "d" | "u"> = {
  matched: "v",
  missing_in_samples: "d",
  missing_properties: "d",
  unindexed_event: "u",
};

const SAMPLE_EVENTS = `[
  { "event_name": "audit.completed", "properties": { "audit_id": "a1", "score": 87, "findings": 2 } }
]`;

function parseCitation(citation: string): { path: string; line: number } | null {
  const match = citation.match(/^(.*):(\d+)$/);
  if (!match) return null;
  return { path: match[1], line: Number(match[2]) };
}

export default function TelemetryView({
  repoRoot,
  prdMarkdown,
}: {
  repoRoot: string;
  prdMarkdown: string;
}) {
  const [audit, setAudit] = useState<TelemetryAuditReport | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [expanded, setExpanded] = useState<string | null>(null);
  const [sourceLine, setSourceLine] = useState<string | null>(null);

  const [eventsText, setEventsText] = useState(SAMPLE_EVENTS);
  const [samplesOpen, setSamplesOpen] = useState(false);
  const [sampleReport, setSampleReport] = useState<TelemetryVerificationReport | null>(
    null,
  );
  const [sampleBusy, setSampleBusy] = useState(false);
  const [sampleError, setSampleError] = useState<string | null>(null);

  const runAudit = useCallback(async () => {
    setBusy(true);
    setError(null);
    try {
      setAudit(
        await runTelemetryAudit({
          prd_markdown: prdMarkdown,
          repo_root: repoRoot,
        }),
      );
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : String(exc));
    } finally {
      setBusy(false);
    }
  }, [prdMarkdown, repoRoot]);

  const toggleRow = useCallback(
    async (key: string, citation: string) => {
      if (expanded === key) {
        setExpanded(null);
        setSourceLine(null);
        return;
      }
      setExpanded(key);
      setSourceLine(null);
      const parsed = parseCitation(citation);
      if (!parsed) return;
      try {
        const res = await getRepoFile({ repo_root: repoRoot, path: parsed.path });
        const lines = res.content.split("\n");
        setSourceLine(lines[parsed.line - 1]?.trim() ?? null);
      } catch {
        setSourceLine(null);
      }
    },
    [expanded, repoRoot],
  );

  const runSamples = useCallback(async () => {
    setSampleBusy(true);
    setSampleError(null);
    try {
      const parsed = JSON.parse(eventsText) as unknown;
      if (!Array.isArray(parsed)) {
        throw new Error("Events must be a JSON array.");
      }
      setSampleReport(
        await verifyTelemetry({
          repo_root: repoRoot,
          events: parsed as Record<string, unknown>[],
        }),
      );
    } catch (exc) {
      setSampleError(exc instanceof Error ? exc.message : String(exc));
    } finally {
      setSampleBusy(false);
    }
  }, [eventsText, repoRoot]);

  const findingCount = audit
    ? audit.missing_events + audit.mismatched_events + audit.undocumented_events
    : 0;

  return (
    <section className="pane-spec" aria-labelledby="telemetry-heading">
      <div className="pane-head">
        <h2 id="telemetry-heading" className="sr-only">
          Telemetry verification
        </h2>
        <span className="tab on">Telemetry</span>
        <span className="meta-right">
          {audit
            ? `${audit.total_code_events} indexed · ${audit.aligned_events} aligned · ${audit.mismatched_events} mismatch · ${audit.missing_events} missing`
            : "spec events vs indexed emitters"}
        </span>
        <button
          type="button"
          className="btn"
          disabled={busy}
          onClick={() => void runAudit()}
        >
          {busy ? "Auditing…" : audit ? "Re-run audit" : "Run audit"}
        </button>
      </div>

      <div className="scroll">
        {error ? (
          <p className="error-banner" role="alert">
            {error}
          </p>
        ) : null}

        {!audit ? (
          <p className="empty-note">
            {busy
              ? "Comparing spec telemetry declarations against the index…"
              : "Run the audit to compare PRD telemetry declarations against indexed emitters."}
          </p>
        ) : (
          <>
            <p className="tv-note mono">
              Indexed definitions — runtime samples unverified
            </p>

            <div className="fa-table">
              <div className="fa-row fa-head mono">
                <span className="fa-flag">Event</span>
                <span className="fa-provider">Required properties</span>
                <span className="fa-observed">Observed at</span>
                <span className="fa-spec">Source</span>
                <span className="fa-status">Status</span>
              </div>

              {audit.rows.map((row) => {
                const meta = STATUS_META[row.status];
                const key = `${row.event_name}:${row.citation}`;
                const isOpen = expanded === key;
                return (
                  <div key={key}>
                    <button
                      type="button"
                      className={`fa-row${meta.row ? ` ${meta.row}` : ""}`}
                      onClick={() => void toggleRow(key, row.citation)}
                    >
                      <span className="fa-flag mono">{row.event_name}</span>
                      <span className="fa-provider tv-props">
                        {row.properties.length > 0
                          ? row.properties.join(" · ")
                          : "—"}
                      </span>
                      <span className="fa-observed mono">
                        {row.citation}
                      </span>
                      <span className="fa-spec mono">
                        {row.source_kind
                          ? row.source_kind.replace(/_/g, " ").toUpperCase()
                          : "—"}
                      </span>
                      <span className={`fa-status mono ${meta.tone}`}>
                        {meta.label}
                      </span>
                    </button>
                    {isOpen ? (
                      <div className="fa-expand mono">
                        {row.status === "missing" ? (
                          <span className="fa-expand-line">
                            Spec expects:{" "}
                            {row.properties.join(", ") || "(no properties)"} —
                            no emit call indexed.
                          </span>
                        ) : row.status === "mismatch" ? (
                          <span className="fa-expand-line">
                            Spec expects props the emitter lacks:{" "}
                            {row.missing_properties.join(", ")} — code emits{" "}
                            {row.properties.join(", ") || "none"}.
                            {sourceLine ? ` · ${sourceLine}` : ""}
                          </span>
                        ) : sourceLine ? (
                          <span className="fa-expand-line">{sourceLine}</span>
                        ) : (
                          <span className="fa-expand-line dim">
                            source line unavailable
                          </span>
                        )}
                      </div>
                    ) : null}
                  </div>
                );
              })}
            </div>

            {findingCount > 0 ? (
              <div className="fa-findings">
                <div className="mono fa-findings-head">
                  Instrumentation findings — {findingCount}
                </div>
                <div className="fa-finding-grid">
                  {audit.missing_events > 0 ? (
                    <div className="fa-finding blocking">
                      <div className="fa-finding-head">
                        <span className="fa-sev mono bad">× MISSING</span>
                        <span className="fa-finding-title">
                          {audit.missing_events} spec event
                          {audit.missing_events === 1 ? "" : "s"} never emitted
                        </span>
                      </div>
                      <p className="fa-finding-body">
                        The spec declares telemetry events with no indexed emit
                        call — spec and instrumentation have diverged.
                      </p>
                    </div>
                  ) : null}
                  {audit.mismatched_events > 0 ? (
                    <div className="fa-finding drift">
                      <div className="fa-finding-head">
                        <span className="fa-sev mono">Δ DRIFT</span>
                        <span className="fa-finding-title">
                          {audit.mismatched_events} property mismatch
                          {audit.mismatched_events === 1 ? "" : "es"}
                        </span>
                      </div>
                      <p className="fa-finding-body">
                        Emitters are missing properties the spec declares — see
                        the MISMATCH rows above.
                      </p>
                    </div>
                  ) : null}
                  {audit.undocumented_events > 0 ? (
                    <div className="fa-finding drift">
                      <div className="fa-finding-head">
                        <span className="fa-sev mono">◌ UNDOCUMENTED</span>
                        <span className="fa-finding-title">
                          {audit.undocumented_events} emitted event
                          {audit.undocumented_events === 1 ? "" : "s"} not in
                          spec
                        </span>
                      </div>
                      <p className="fa-finding-body">
                        Code emits telemetry the spec never declares.
                      </p>
                    </div>
                  ) : null}
                </div>
              </div>
            ) : null}

            <div className="fa-foot mono">
              <span>{audit.total_spec_events} events specified</span>
              <span className="ok">✓ {audit.aligned_events} aligned</span>
              {audit.mismatched_events > 0 ? (
                <span className="warn">
                  Δ {audit.mismatched_events} mismatch
                </span>
              ) : null}
              {audit.missing_events > 0 ? (
                <span className="bad">× {audit.missing_events} missing</span>
              ) : null}
              {audit.undocumented_events > 0 ? (
                <span className="dim">
                  ◌ {audit.undocumented_events} undocumented
                </span>
              ) : null}
              <span className="tv-cli">
                attestline telemetry-verify --repo . --events-file events.json
              </span>
            </div>

            <div className="tv-samples">
              <button
                type="button"
                className="tv-samples-toggle mono"
                onClick={() => setSamplesOpen((open) => !open)}
              >
                {samplesOpen ? "▾" : "▸"} Runtime samples — observed events vs
                contracts
              </button>
              {samplesOpen ? (
                <div className="tv-samples-body">
                  <textarea
                    className="prd-source"
                    value={eventsText}
                    onChange={(event) => setEventsText(event.target.value)}
                    spellCheck={false}
                    rows={5}
                    aria-label="Observed events JSON array"
                  />
                  <div className="form-row">
                    <button
                      type="button"
                      className="btn"
                      disabled={sampleBusy}
                      onClick={() => void runSamples()}
                    >
                      {sampleBusy ? "Verifying…" : "Verify samples"}
                    </button>
                  </div>
                  {sampleError ? (
                    <p className="error-banner" role="alert">
                      {sampleError}
                    </p>
                  ) : null}
                  {sampleReport ? (
                    <>
                      <div className="score-strip">
                        <span>{sampleReport.total_code_events} code events</span>
                        <span>{sampleReport.total_observed_events} observed</span>
                        <span>{sampleReport.matched_events} matched</span>
                      </div>
                      {sampleReport.items.length === 0 ? (
                        <p className="empty-note">
                          No drift items — observed telemetry matches indexed
                          contracts.
                        </p>
                      ) : (
                        sampleReport.items.map((item) => (
                          <div
                            className="ev-card"
                            key={`${item.event_name}-${item.citation}`}
                          >
                            <div className="ev-head">
                              <span className={`chip ${SAMPLE_TONE[item.status]}`}>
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
                                    missing props:{" "}
                                    {item.missing_properties.join(", ")}
                                  </span>
                                ) : null}
                                {item.extra_properties.length > 0 ? (
                                  <span className="remediation">
                                    extra props:{" "}
                                    {item.extra_properties.join(", ")}
                                  </span>
                                ) : null}
                              </div>
                            ) : null}
                          </div>
                        ))
                      )}
                    </>
                  ) : null}
                </div>
              ) : null}
            </div>
          </>
        )}
      </div>
    </section>
  );
}
