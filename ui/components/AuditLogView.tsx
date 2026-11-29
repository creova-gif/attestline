"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { getAuditLog } from "@/lib/api";
import type { AuditEvent, AuditLogResponse } from "@/lib/types";

const KNOWN_EVENTS = [
  "",
  "auth_failure",
  "admin_denied",
  "repo_root_denied",
  "rate_limited",
  "webhook_signature_invalid",
  "audit_log_read",
  "org_created",
  "org_key_issued",
  "org_key_revoked",
  "org_roots_updated",
] as const;

function eventTone(event: string): "d" | "u" | "" {
  if (
    event.endsWith("_denied") ||
    event.endsWith("_failure") ||
    event.endsWith("_invalid")
  ) {
    return "d";
  }
  if (event === "rate_limited") return "u";
  return "";
}

function EventRow({ event }: { event: AuditEvent }) {
  const fieldEntries = Object.entries(event.fields);
  return (
    <details className="req audit-row">
      <summary>
        <span className="mono">{event.timestamp}</span>
        <span className={`chip ${eventTone(event.event)}`.trim()}>
          {event.event}
        </span>
        {event.org_id ? (
          <span className="cite">{event.org_id}</span>
        ) : (
          <span className="cite dim">unattributed</span>
        )}
      </summary>
      {fieldEntries.length === 0 ? (
        <p className="field-note">No additional fields.</p>
      ) : (
        <dl className="mono-block">
          {fieldEntries.map(([key, value]) => (
            <div className="audit-field" key={key}>
              <dt>{key}</dt>
              <dd>{value}</dd>
            </div>
          ))}
        </dl>
      )}
    </details>
  );
}

export default function AuditLogView() {
  const [result, setResult] = useState<AuditLogResponse | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [eventFilter, setEventFilter] = useState("");
  const [orgFilter, setOrgFilter] = useState("");
  const [sinceFilter, setSinceFilter] = useState("");
  const latestRequest = useRef(0);

  const load = useCallback(async () => {
    const requestId = ++latestRequest.current;
    setBusy(true);
    setError(null);
    try {
      const next = await getAuditLog({
        event: eventFilter || undefined,
        org_id: orgFilter || undefined,
        since: sinceFilter || undefined,
        limit: 200,
      });
      if (requestId === latestRequest.current) setResult(next);
    } catch (exc) {
      if (requestId === latestRequest.current) {
        setError(exc instanceof Error ? exc.message : String(exc));
      }
    } finally {
      if (requestId === latestRequest.current) setBusy(false);
    }
  }, [eventFilter, orgFilter, sinceFilter]);

  useEffect(() => {
    void load();
  }, [load]);

  return (
    <section className="pane-spec" aria-labelledby="audit-log-heading">
      <div className="pane-head">
        <h2 id="audit-log-heading" className="sr-only">
          Audit log
        </h2>
        <span className="tab on">Audit log</span>
        <span className="meta-right">
          {result && !result.configured
            ? "store not configured"
            : "persisted security events"}
        </span>
      </div>

      <div className="scroll">
        <div className="form-row">
          <label className="rail-field">
            <span>Event</span>
            <select
              value={eventFilter}
              onChange={(e) => setEventFilter(e.target.value)}
            >
              {KNOWN_EVENTS.map((name) => (
                <option key={name} value={name}>
                  {name || "All events"}
                </option>
              ))}
            </select>
          </label>
          <label className="rail-field">
            <span>Org (admin)</span>
            <input
              type="text"
              value={orgFilter}
              onChange={(e) => setOrgFilter(e.target.value)}
              placeholder="org id"
            />
          </label>
          <label className="rail-field">
            <span>Since (ISO-8601)</span>
            <input
              type="text"
              value={sinceFilter}
              onChange={(e) => setSinceFilter(e.target.value)}
              placeholder="2025-01-01T00:00:00Z"
            />
          </label>
          <button
            type="button"
            className="btn ghost"
            disabled={busy}
            onClick={() => void load()}
          >
            {busy ? "Loading…" : "Apply"}
          </button>
        </div>
        <p className="field-note">
          Org API keys only see their own org&apos;s events — the org filter
          applies to admin/open-mode callers only.
        </p>

        {error ? (
          <p className="error-banner" role="alert">
            {error}
          </p>
        ) : null}

        {!result ? (
          <p className="empty-note">
            {busy ? "Loading audit events…" : "No audit data yet."}
          </p>
        ) : !result.configured ? (
          <p className="empty-note">
            No audit store configured — set{" "}
            <span className="mono">PMCURSOR_AUDIT_LOG</span> to a JSONL path to
            persist security events. Events still emit on the{" "}
            <span className="mono">pmcursor.audit</span> logger.
          </p>
        ) : result.events.length === 0 ? (
          <p className="empty-note">
            No events match the current filters.
          </p>
        ) : (
          result.events.map((event, i) => (
            <EventRow key={`${event.timestamp}-${i}`} event={event} />
          ))
        )}
      </div>
    </section>
  );
}
