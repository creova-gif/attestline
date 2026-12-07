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

type Severity = "alert" | "warn" | "ok" | "info";

const SEV_LABEL: Record<Severity, string> = {
  alert: "× alert",
  warn: "Δ warn",
  ok: "✓ ok",
  info: "◦ info",
};

function severityOf(event: string): Severity {
  if (
    event.endsWith("_denied") ||
    event.endsWith("_failure") ||
    event.endsWith("_invalid")
  ) {
    return "alert";
  }
  if (event === "rate_limited" || event === "repo_disconnected") return "warn";
  if (
    event.endsWith("_created") ||
    event.endsWith("_issued") ||
    event.endsWith("_minted") ||
    event.endsWith("_updated") ||
    event.endsWith("_resumed")
  ) {
    return "ok";
  }
  return "info";
}

function actorOf(event: AuditEvent): string {
  return (
    event.fields.actor ??
    event.fields.login ??
    event.fields.key_id ??
    event.fields.user ??
    "system"
  );
}

function scopeOf(event: AuditEvent): string {
  if (event.org_id) return `org/${event.org_id}`;
  const root = event.fields.repo_root;
  if (root) return root.split("/").filter(Boolean).slice(-2).join("/");
  return "—";
}

function ipOf(event: AuditEvent): string {
  return event.fields.client_ip ?? event.fields.actor_ip ?? "—";
}

function shortTimestamp(ts: string): string {
  return ts.replace(/\.\d+/, "").replace("+00:00", "Z");
}

function eventDetail(event: AuditEvent): string | null {
  const parts = [event.fields.reason, event.fields.detail, event.fields.message]
    .filter((v): v is string => Boolean(v))
    .map((v) => `— ${v}`);
  return parts.length > 0 ? parts.join("  ") : null;
}

function payloadJson(event: AuditEvent): string {
  return JSON.stringify(
    { event: event.event, org_id: event.org_id || undefined, ...event.fields },
    null,
    2,
  );
}

function EventRow({ event }: { event: AuditEvent }) {
  const sev = severityOf(event.event);
  const detail = eventDetail(event);
  return (
    <details className="audit-row">
      <summary className="audit-line">
        <span className={`audit-sev ${sev}`}>{SEV_LABEL[sev]}</span>
        <span className="audit-ts mono">{shortTimestamp(event.timestamp)}</span>
        <span className="audit-actor">{actorOf(event)}</span>
        <span className="audit-event">
          <span className="mono">{event.event}</span>
          {detail ? <span className="audit-detail">{detail}</span> : null}
        </span>
        <span className="audit-scope mono">{scopeOf(event)}</span>
        <span className="audit-ip mono">{ipOf(event)}</span>
      </summary>
      <div className="audit-payload">
        <pre className="mono audit-payload-json">{payloadJson(event)}</pre>
      </div>
    </details>
  );
}

function csvEscape(value: string): string {
  return `"${value.replace(/"/g, '""')}"`;
}

function exportCsv(events: AuditEvent[]) {
  const header = ["severity", "timestamp", "actor", "event", "scope", "ip", "org_id", "fields"];
  const lines = events.map((e) =>
    [
      severityOf(e.event),
      e.timestamp,
      actorOf(e),
      e.event,
      scopeOf(e),
      ipOf(e),
      e.org_id,
      JSON.stringify(e.fields),
    ]
      .map(csvEscape)
      .join(","),
  );
  const blob = new Blob([[header.map(csvEscape).join(","), ...lines].join("\n")], {
    type: "text/csv",
  });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = "attestline-audit-log.csv";
  a.click();
  URL.revokeObjectURL(url);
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

  const eventCount = result?.events.length ?? 0;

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
            : `${eventCount} events`}
        </span>
      </div>

      <div className="scroll">
        <div className="audit-filters">
          <label className="audit-filter">
            <span className="audit-filter-label mono">EVENT</span>
            <select
              value={eventFilter}
              onChange={(e) => setEventFilter(e.target.value)}
            >
              {KNOWN_EVENTS.map((name) => (
                <option key={name} value={name}>
                  {name || "All types"}
                </option>
              ))}
            </select>
          </label>
          <label className="audit-filter">
            <span className="audit-filter-label mono">ORG</span>
            <input
              type="text"
              value={orgFilter}
              onChange={(e) => setOrgFilter(e.target.value)}
              placeholder="org id (admin)"
            />
          </label>
          <label className="audit-filter">
            <span className="audit-filter-label mono">SINCE</span>
            <input
              type="text"
              value={sinceFilter}
              onChange={(e) => setSinceFilter(e.target.value)}
              placeholder="2025-01-01T00:00:00Z"
            />
          </label>
          <button
            type="button"
            className="btn ghost audit-apply"
            disabled={busy}
            onClick={() => void load()}
          >
            {busy ? "Loading…" : "Apply"}
          </button>
          <span className="audit-filter-spacer" />
          <span className="audit-count mono">
            {eventCount} event{eventCount === 1 ? "" : "s"}
          </span>
          <button
            type="button"
            className="btn ghost"
            disabled={eventCount === 0}
            onClick={() => result && exportCsv(result.events)}
          >
            Export CSV
          </button>
        </div>
        <p className="field-note">
          Org API keys only see their own org&apos;s events — the org filter
          applies to admin/open-mode callers only. Click a row for the full
          payload.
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
            <span className="mono">ATTESTLINE_AUDIT_LOG</span> to a JSONL path to
            persist security events. Events still emit on the{" "}
            <span className="mono">attestline.audit</span> logger.
          </p>
        ) : result.events.length === 0 ? (
          <p className="empty-note">
            No events match the current filters.
          </p>
        ) : (
          <div className="audit-table">
            <div className="audit-head mono">
              <span className="audit-sev-head">Sev</span>
              <span className="audit-ts-head">Timestamp (UTC)</span>
              <span className="audit-actor-head">Actor</span>
              <span className="audit-event-head">Event</span>
              <span className="audit-scope-head">Scope</span>
              <span className="audit-ip-head">IP</span>
            </div>
            {result.events.map((event, i) => (
              <EventRow key={`${event.timestamp}-${i}`} event={event} />
            ))}
          </div>
        )}
      </div>
    </section>
  );
}
