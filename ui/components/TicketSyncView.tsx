"use client";

import { useEffect, useState } from "react";
import {
  ApiError,
  auditTicket,
  getAuditLog,
  getPublishProviders,
  publishRelease,
} from "@/lib/api";
import type {
  AuditEvent,
  PublishProvidersStatus,
  TicketProvider,
  TicketSyncReport,
} from "@/lib/types";

interface ProviderMeta {
  label: string;
  webhookPath: string;
  signatureHeader: string;
  deliveryHeader: string;
  secretEnv: string;
  apiKeyEnv: string;
  publishTargetHint: string;
}

const PROVIDERS: Record<TicketProvider, ProviderMeta> = {
  linear: {
    label: "Linear",
    webhookPath: "/v1/webhooks/linear",
    signatureHeader: "Linear-Signature",
    deliveryHeader: "Linear-Delivery",
    secretEnv: "ATTESTLINE_LINEAR_WEBHOOK_SECRET",
    apiKeyEnv: "LINEAR_API_KEY / ATTESTLINE_LINEAR_API_KEY",
    publishTargetHint: "e.g. ENG-42",
  },
  jira: {
    label: "Jira",
    webhookPath: "/v1/webhooks/jira",
    signatureHeader: "X-Hub-Signature",
    deliveryHeader: "X-Atlassian-Webhook-Identifier",
    secretEnv: "ATTESTLINE_JIRA_WEBHOOK_SECRET",
    apiKeyEnv: "JIRA_API_TOKEN / ATTESTLINE_JIRA_API_TOKEN",
    publishTargetHint: "e.g. PROJ-123",
  },
};

const SAMPLE = {
  ticket_id: "ENG-42",
  title: "Orders API returns stale totals",
  description:
    "GET /orders/{order_id} should return Order with order_id, total_cents, and currency fields per PROJECT_SPEC.md §3. Audit events must be emitted for every state transition.",
};

function timeAgo(iso: string): string {
  const then = new Date(iso).getTime();
  if (Number.isNaN(then)) return iso;
  const mins = Math.max(0, Math.round((Date.now() - then) / 60000));
  if (mins < 1) return "just now";
  if (mins < 60) return `${mins}m ago`;
  const hours = Math.floor(mins / 60);
  if (hours < 24) return `${hours}h ago`;
  return `${Math.floor(hours / 24)}d ago`;
}

export default function TicketSyncView({
  active = true,
  repoRoot,
}: {
  active?: boolean;
  repoRoot: string;
}) {
  const [provider, setProvider] = useState<TicketProvider>("linear");
  const [providers, setProviders] = useState<PublishProvidersStatus | null>(
    null,
  );
  const [events, setEvents] = useState<AuditEvent[]>([]);
  const [ticketId, setTicketId] = useState(SAMPLE.ticket_id);
  const [title, setTitle] = useState(SAMPLE.title);
  const [description, setDescription] = useState(SAMPLE.description);
  const [report, setReport] = useState<TicketSyncReport | null>(null);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [publishState, setPublishState] = useState<
    | { status: "idle" }
    | { status: "running" }
    | {
        status: "done";
        dryRun: boolean;
        statusCode: number;
        url: string;
      }
    | { status: "error"; message: string }
  >({ status: "idle" });

  const meta = PROVIDERS[provider];
  const publishConfigured = providers?.[provider] ?? false;

  useEffect(() => {
    if (!active) return;
    let cancelled = false;
    getPublishProviders()
      .then((p) => {
        if (!cancelled) setProviders(p);
      })
      .catch(() => {});
    getAuditLog({ limit: 50 })
      .then((res) => {
        if (!cancelled) setEvents(res.events);
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, [active]);

  const runAudit = async () => {
    setRunning(true);
    setError(null);
    setPublishState({ status: "idle" });
    try {
      const res = await auditTicket({
        ticket_id: ticketId.trim() || SAMPLE.ticket_id,
        title: title.trim() || SAMPLE.title,
        description: description.trim() || SAMPLE.description,
        provider,
        repo_root: repoRoot,
      });
      setReport(res);
    } catch (e) {
      setError(
        e instanceof ApiError
          ? `${e.status}: ${e.message.replace(/^Attestline API \d+: /, "")}`
          : e instanceof Error
            ? e.message
            : String(e),
      );
    } finally {
      setRunning(false);
    }
  };

  const dryRunPublish = async () => {
    if (!report) return;
    setPublishState({ status: "running" });
    try {
      const res = await publishRelease({
        provider,
        target: report.ticket_id,
        body: report.comment_markdown,
        dry_run: true,
      });
      setPublishState({
        status: "done",
        dryRun: res.dry_run,
        statusCode: res.status_code,
        url: res.url,
      });
    } catch (e) {
      setPublishState({
        status: "error",
        message: e instanceof Error ? e.message : String(e),
      });
    }
  };

  const relatedEvents = events.filter((ev) =>
    /webhook|ticket|publish|linear|jira/i.test(ev.event),
  );

  return (
    <div className="ticket-view">
      <div className="ticket-head">
        <div>
          <h1 className="ticket-title">Ticket sync</h1>
          <p className="ticket-sub">
            {meta.label} webhook → drift audit → comment preview → publish
          </p>
        </div>
        <div className="ticket-tabs" role="tablist">
          {(["linear", "jira"] as const).map((p) => (
            <button
              key={p}
              type="button"
              role="tab"
              aria-selected={provider === p}
              className={`ticket-tab${provider === p ? " ticket-tab-active" : ""}`}
              onClick={() => {
                setProvider(p);
                setReport(null);
                setPublishState({ status: "idle" });
              }}
            >
              {PROVIDERS[p].label}
            </button>
          ))}
        </div>
      </div>

      <div className="ticket-grid">
        <div className="ticket-col">
          <section className="ticket-card">
            <div className="ticket-card-head">
              <h2>Connection</h2>
              <span
                className={`ticket-chip ${publishConfigured ? "ticket-chip-ok" : "ticket-chip-off"}`}
              >
                {publishConfigured
                  ? "PUBLISH CONFIGURED"
                  : "PUBLISH NOT CONFIGURED"}
              </span>
            </div>
            <div className="ticket-kv">
              <span className="ticket-k">webhook endpoint</span>
              <code className="ticket-v mono">POST {meta.webhookPath}</code>
            </div>
            <div className="ticket-kv">
              <span className="ticket-k">signature header</span>
              <code className="ticket-v mono">{meta.signatureHeader}</code>
            </div>
            <div className="ticket-kv">
              <span className="ticket-k">dedup header</span>
              <code className="ticket-v mono">{meta.deliveryHeader}</code>
            </div>
            <div className="ticket-kv">
              <span className="ticket-k">webhook secret</span>
              <code className="ticket-v mono">{meta.secretEnv}</code>
            </div>
            <div className="ticket-kv">
              <span className="ticket-k">publish token</span>
              <code className="ticket-v mono">{meta.apiKeyEnv}</code>
            </div>
            <p className="ticket-note">
              Inbound deliveries are HMAC-verified before processing; invalid
              signatures are rejected with 401 and audit-logged. Whether the
              webhook secret env var is set is only visible via{" "}
              <code>attestline doctor</code> — the API doesn&apos;t expose it.
            </p>
          </section>

          <section className="ticket-card">
            <div className="ticket-card-head">
              <h2>What actually happens</h2>
            </div>
            <ol className="ticket-flow">
              <li>
                <strong>{meta.label} posts a webhook</strong> — issue created
                or updated
              </li>
              <li>
                Signature verified (<code>{meta.signatureHeader}</code>) →
                duplicate deliveries suppressed via{" "}
                <code>{meta.deliveryHeader}</code>
              </li>
              <li>
                Ticket title + description audited as a spec against the
                indexed repo (<code>check_spec_drift</code>)
              </li>
              <li>
                A markdown comment is generated — publish it back with{" "}
                <code>POST /v1/publish</code> or{" "}
                <code>attestline publish --provider {provider}</code>
              </li>
            </ol>
            <p className="ticket-note">
              Attestline does <strong>not</strong> create issues from findings,
              map finding fields to Linear properties, or sync issue states
              back — Paper&apos;s mapping rules and state-transition table
              describe a workflow that doesn&apos;t exist. The real
              integration is ticket→audit→comment.
            </p>
          </section>
        </div>

        <div className="ticket-col">
          <section className="ticket-card">
            <div className="ticket-card-head">
              <h2>Audit a ticket — real preview</h2>
              <button
                type="button"
                className="ticket-btn ticket-btn-primary"
                onClick={() => void runAudit()}
                disabled={running}
              >
                {running ? "Auditing…" : "Run ticket audit"}
              </button>
            </div>
            <div className="ticket-form">
              <label className="ticket-field">
                <span className="ticket-k">ticket id</span>
                <input
                  className="ticket-input mono"
                  value={ticketId}
                  onChange={(e) => setTicketId(e.target.value)}
                  placeholder={meta.publishTargetHint}
                />
              </label>
              <label className="ticket-field">
                <span className="ticket-k">title</span>
                <input
                  className="ticket-input"
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                />
              </label>
              <label className="ticket-field">
                <span className="ticket-k">description (audited as spec)</span>
                <textarea
                  className="ticket-input ticket-textarea mono"
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                  rows={4}
                />
              </label>
            </div>
            {error && <div className="ticket-error mono">{error}</div>}
            {report && (
              <div className="ticket-result">
                <div className="ticket-result-meta mono">
                  score {report.drift_report.alignment_score.overall_score}
                  /100 · {report.drift_report.findings.length} findings ·{" "}
                  {report.drift_report.matched_contracts}/
                  {report.drift_report.total_spec_contracts} matched
                </div>
                <pre className="ticket-comment mono">
                  {report.comment_markdown}
                </pre>
                <div className="ticket-publish-row">
                  <button
                    type="button"
                    className="ticket-btn"
                    onClick={() => void dryRunPublish()}
                    disabled={publishState.status === "running"}
                  >
                    {publishState.status === "running"
                      ? "Publishing…"
                      : "Dry-run publish"}
                  </button>
                  {publishState.status === "done" && (
                    <span className="ticket-publish-result mono">
                      {publishState.dryRun ? "DRY RUN" : "LIVE"} · HTTP{" "}
                      {publishState.statusCode} → {publishState.url}
                    </span>
                  )}
                  {publishState.status === "error" && (
                    <span className="ticket-publish-result ticket-publish-err mono">
                      {publishState.message}
                    </span>
                  )}
                </div>
                {!publishConfigured && (
                  <p className="ticket-note">
                    Publish token not configured — set{" "}
                    <code>{meta.apiKeyEnv}</code> on the API deployment. The
                    audit and comment preview work without it.
                  </p>
                )}
              </div>
            )}
          </section>

          <section className="ticket-card">
            <div className="ticket-card-head">
              <h2>Recent integration events</h2>
              <span className="ticket-count mono">
                {relatedEvents.length} in audit log
              </span>
            </div>
            {relatedEvents.length === 0 ? (
              <p className="ticket-note">
                No webhook/publish events recorded yet. Signature failures
                appear here as <code>webhook_signature_invalid</code>.
              </p>
            ) : (
              <ul className="ticket-events">
                {relatedEvents.slice(0, 8).map((ev, i) => (
                  <li key={i} className="ticket-event">
                    <span className="ticket-event-time mono">
                      {timeAgo(ev.timestamp)}
                    </span>
                    <span className="ticket-event-name mono">{ev.event}</span>
                    <span className="ticket-event-fields mono">
                      {Object.entries(ev.fields)
                        .slice(0, 2)
                        .map(([k, v]) => `${k}=${v}`)
                        .join(" · ")}
                    </span>
                  </li>
                ))}
              </ul>
            )}
            <p className="ticket-note">
              Delivery retries, queue depth, and per-delivery latency aren&apos;t
              tracked — the audit log records signature failures and publish
              events only. Paper&apos;s delivery table and 24h replay window
              aren&apos;t API-visible.
            </p>
          </section>
        </div>
      </div>
    </div>
  );
}
