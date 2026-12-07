"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { getAuditLog, getAuditRuns } from "@/lib/api";
import type { AuditEvent, AuditRunRecord, DriftReport, RepoMap } from "@/lib/types";
import type { View } from "@/components/Workspace";

const DISMISS_KEY = "attestline:notifications-dismissed";

function loadJson<T>(key: string, fallback: T): T {
  try {
    const raw = localStorage.getItem(key);
    return raw ? (JSON.parse(raw) as T) : fallback;
  } catch {
    return fallback;
  }
}

function timeAgo(iso: string): string {
  const then = new Date(iso).getTime();
  if (Number.isNaN(then)) return iso;
  const mins = Math.max(0, Math.round((Date.now() - then) / 60000));
  if (mins < 1) return "just now";
  if (mins < 60) return `${mins} min ago`;
  const hours = Math.floor(mins / 60);
  if (hours < 24) return `${hours} h ago`;
  return `${Math.floor(hours / 24)} d ago`;
}

interface Notice {
  id: string;
  kind: "block" | "warn" | "ok" | "info";
  title: string;
  when: string;
  detail: string;
  actions: { label: string; target: View }[];
}

const AUDIT_LABEL: Record<string, string> = {
  repo_disconnected: "Repository disconnected",
  prd_repaired: "PRD citations repaired",
  api_key_created: "API key created",
  api_key_revoked: "API key revoked",
  org_created: "Organization created",
  workspace_root_added: "Workspace root added",
};

export default function NotificationsView({
  active = true,
  repoMap,
  report,
  onNavigate,
  onOpenIntegrations,
}: {
  active?: boolean;
  repoMap: RepoMap | null;
  report: DriftReport | null;
  onNavigate?: (view: View) => void;
  onOpenIntegrations?: () => void;
}) {
  const [auditEvents, setAuditEvents] = useState<AuditEvent[]>([]);
  const [runs, setRuns] = useState<AuditRunRecord[]>([]);
  const [runsConfigured, setRunsConfigured] = useState<boolean | null>(null);
  const [dismissed, setDismissed] = useState<string[]>([]);

  const load = useCallback(async () => {
    const [log, runRes] = await Promise.allSettled([
      getAuditLog({ limit: 30 }),
      getAuditRuns(10),
    ]);
    if (log.status === "fulfilled") setAuditEvents(log.value.events);
    if (runRes.status === "fulfilled") {
      setRuns(runRes.value.runs);
      setRunsConfigured(runRes.value.configured);
    } else {
      setRunsConfigured(false);
    }
  }, []);

  useEffect(() => {
    if (active) {
      void load();
      setDismissed(loadJson<string[]>(DISMISS_KEY, []));
    }
  }, [active, load]);

  const notices = useMemo<Notice[]>(() => {
    const out: Notice[] = [];

    if (report && report.findings.length > 0) {
      const blocking = report.findings.filter(
        (f) => f.severity === "critical" || f.severity === "high",
      );
      if (blocking.length > 0) {
        out.push({
          id: "drift-blocking",
          kind: "block",
          title: `Drift report has ${blocking.length} blocking finding${blocking.length === 1 ? "" : "s"}`,
          when: "latest audit",
          detail: `alignment ${report.alignment_score.overall_score}/100 — gate requires 0 blocking findings`,
          actions: [
            { label: "View findings", target: "evidence" },
            { label: "Open report", target: "workspace" },
          ],
        });
      } else {
        out.push({
          id: "drift-clean",
          kind: "ok",
          title: "Latest drift report has no blocking findings",
          when: "latest audit",
          detail: `alignment ${report.alignment_score.overall_score}/100 · ${report.findings.length} lower-severity finding${report.findings.length === 1 ? "" : "s"}`,
          actions: [{ label: "View findings", target: "evidence" }],
        });
      }
    }

    for (const run of runs.slice(0, 3)) {
      out.push({
        id: `run-${run.timestamp}-${run.score}`,
        kind: run.status === "BLOCKED" ? "block" : "info",
        title: `Audit run ${run.status.toLowerCase().replace(/_/g, " ")}`,
        when: timeAgo(run.timestamp),
        detail: `score ${run.score}/100 · ${run.findings_total} findings · ${run.matched_contracts}/${run.total_spec_contracts} contracts matched`,
        actions: [{ label: "History", target: "history" }],
      });
    }

    for (const ev of auditEvents.slice(0, 12)) {
      const known = AUDIT_LABEL[ev.event];
      out.push({
        id: `audit-${ev.timestamp}-${ev.event}`,
        kind: ev.event.includes("disconnect") || ev.event.includes("revoked")
          ? "warn"
          : "info",
        title: known ?? ev.event.replace(/_/g, " "),
        when: timeAgo(ev.timestamp),
        detail: Object.entries(ev.fields)
          .slice(0, 2)
          .map(([k, v]) => `${k}: ${v}`)
          .join(" · ") || "recorded in audit log",
        actions: [{ label: "Audit log", target: "audit-log" }],
      });
    }

    if (repoMap) {
      const contracts =
        repoMap.models.length +
        repoMap.routes.length +
        repoMap.telemetry.length +
        repoMap.adrs.length;
      out.push({
        id: "index-state",
        kind: "ok",
        title: "Repository index loaded",
        when: "current session",
        detail: `${repoMap.indexed_files.length} files · ${contracts} contracts in memory`,
        actions: [{ label: "Index status", target: "repo-index" }],
      });
    }

    return out
      .filter((n) => !dismissed.includes(n.id))
      .sort((a, b) => {
        const rank = { block: 0, warn: 1, ok: 2, info: 3 } as const;
        return rank[a.kind] - rank[b.kind];
      });
  }, [report, runs, auditEvents, repoMap, dismissed]);

  const unread = notices.filter((n) => n.kind === "block" || n.kind === "warn");
  const earlier = notices.filter((n) => n.kind === "ok" || n.kind === "info");

  const dismiss = (id: string) => {
    setDismissed((prev) => {
      const next = [...prev, id];
      try {
        localStorage.setItem(DISMISS_KEY, JSON.stringify(next));
      } catch {
        /* storage unavailable */
      }
      return next;
    });
  };

  const mark = (kind: Notice["kind"]) =>
    kind === "block" ? "×" : kind === "warn" ? "Δ" : kind === "ok" ? "✓" : "≡";

  const card = (n: Notice) => (
    <div key={n.id} className={`ntf-card ntf-${n.kind}`}>
      <span className="ntf-mark mono" aria-hidden="true">
        {mark(n.kind)}
      </span>
      <div className="ntf-body">
        <div className="ntf-top">
          <span className="ntf-title">{n.title}</span>
          <span className="ntf-when mono">{n.when}</span>
        </div>
        <p className="ntf-detail">{n.detail}</p>
        <div className="ntf-actions">
          {n.actions.map((a) => (
            <button
              key={a.label}
              type="button"
              className="int-link"
              onClick={() => onNavigate?.(a.target)}
            >
              {a.label}
            </button>
          ))}
          <button
            type="button"
            className="int-link ntf-dismiss"
            onClick={() => dismiss(n.id)}
          >
            Dismiss
          </button>
        </div>
      </div>
    </div>
  );

  return (
    <section className="pane-spec" aria-labelledby="ntf-heading">
      <div className="pane-head">
        <h2 id="ntf-heading" className="sr-only">
          Notifications
        </h2>
        <span className="tab on">Notifications</span>
        <span className="meta-right">
          {unread.length > 0 ? `${unread.length} unread` : ""}
        </span>
      </div>

      <div className="scroll ntf-wrap">
        <div className="ntf-col">
          {unread.length > 0 ? (
            <>
              <span className="ntf-section">UNREAD</span>
              {unread.map(card)}
            </>
          ) : null}
          {earlier.length > 0 ? (
            <>
              <span className="ntf-section">EARLIER</span>
              {earlier.map(card)}
            </>
          ) : null}
          {notices.length === 0 ? (
            <p className="field-note">
              No notifications yet — they appear here from audit events, drift
              reports, and index state.
            </p>
          ) : null}

          <div className="ntf-prefs">
            <span className="ntf-prefs-text">
              Source: audit log + latest drift report + run history
              {runsConfigured === false
                ? " · run history not configured on this deployment"
                : ""}
              {" — "}no email/push delivery is implemented; this is an in-app
              activity feed.
            </span>
            {onOpenIntegrations ? (
              <button
                type="button"
                className="int-link"
                onClick={onOpenIntegrations}
              >
                Integrations →
              </button>
            ) : null}
          </div>
        </div>
      </div>
    </section>
  );
}
