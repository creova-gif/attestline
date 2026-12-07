"use client";

import { useEffect, useState } from "react";
import {
  ApiError,
  getOrgMe,
  getSSOStatus,
  listArtifacts,
} from "@/lib/api";
import type { DriftReport, WhoAmI } from "@/lib/types";

type ProbeState =
  | { status: "idle" }
  | { status: "loading" }
  | { status: "ok" }
  | { status: "error"; message: string; code: number | null };

function errInfo(e: unknown): { message: string; code: number | null } {
  if (e instanceof ApiError) {
    return { message: e.message.replace(/^Attestline API \d+: /, ""), code: e.status };
  }
  return {
    message: e instanceof Error ? e.message : String(e),
    code: null,
  };
}

function timeAgoMs(ms: number): string {
  const mins = Math.max(0, Math.round((Date.now() - ms) / 60000));
  if (mins < 1) return "just now";
  if (mins < 60) return `${mins}m ago`;
  const hours = Math.floor(mins / 60);
  if (hours < 24) return `${hours}h ago`;
  return `${Math.floor(hours / 24)}d ago`;
}

function Card({
  num,
  mark,
  markTone,
  title,
  live,
  children,
  action,
}: {
  num: string;
  mark: string;
  markTone: "ok" | "warn" | "err" | "info" | "dim";
  title: string;
  live?: React.ReactNode;
  children?: React.ReactNode;
  action?: React.ReactNode;
}) {
  const toneCls =
    markTone === "ok"
      ? "states-mark states-mark-ok"
      : markTone === "warn"
        ? "states-mark states-mark-warn"
        : markTone === "err"
          ? "states-mark states-mark-err"
          : markTone === "info"
            ? "states-mark states-mark-info"
            : "states-mark";
  return (
    <section className="states-card">
      <div className="states-card-top">
        <span className="states-num mono">{num}</span>
        <span className={toneCls} aria-hidden="true">
          {mark}
        </span>
        <h3 className="states-card-title">{title}</h3>
        {live && <span className="states-live mono">{live}</span>}
      </div>
      {children}
      {action && <div className="states-card-action">{action}</div>}
    </section>
  );
}

export default function SystemStatesView({
  active = true,
  report,
  dirty,
  error,
  busy,
  who,
  onRunAudit,
}: {
  active?: boolean;
  report: DriftReport | null;
  dirty: boolean;
  error: string | null;
  busy: "audit" | "checklist" | null;
  who: WhoAmI | null;
  onRunAudit?: () => void;
}) {
  const [orgProbe, setOrgProbe] = useState<ProbeState>({ status: "idle" });
  const [ssoProbe, setSsoProbe] = useState<ProbeState>({ status: "idle" });
  const [online, setOnline] = useState(true);
  const [rateLimited, setRateLimited] = useState<number | null>(null);
  const [oldestLink, setOldestLink] = useState<number | null>(null);
  const [linkCount, setLinkCount] = useState(0);

  useEffect(() => {
    setOnline(typeof navigator === "undefined" ? true : navigator.onLine);
    const up = () => setOnline(true);
    const down = () => setOnline(false);
    window.addEventListener("online", up);
    window.addEventListener("offline", down);
    return () => {
      window.removeEventListener("online", up);
      window.removeEventListener("offline", down);
    };
  }, []);

  useEffect(() => {
    if (!active) return;
    let cancelled = false;
    const note = (e: unknown) => {
      const info = errInfo(e);
      if (info.code === 429) setRateLimited(info.code);
      return info;
    };

    setOrgProbe({ status: "loading" });
    getOrgMe()
      .then(() => {
        if (!cancelled) setOrgProbe({ status: "ok" });
      })
      .catch((e: unknown) => {
        if (!cancelled) setOrgProbe({ status: "error", ...note(e) });
      });

    setSsoProbe({ status: "loading" });
    getSSOStatus()
      .then(() => {
        if (!cancelled) setSsoProbe({ status: "ok" });
      })
      .catch((e: unknown) => {
        if (!cancelled) setSsoProbe({ status: "error", ...note(e) });
      });

    listArtifacts({})
      .then((res) => {
        if (cancelled) return;
        const links = res.artifacts.flatMap((a) =>
          a.links
            .filter((l) => l.verified_at)
            .map((l) => new Date(l.verified_at as string).getTime())
            .filter((t) => !Number.isNaN(t)),
        );
        setLinkCount(links.length);
        setOldestLink(links.length ? Math.min(...links) : null);
      })
      .catch(() => {
        if (!cancelled) {
          setLinkCount(-1);
          setOldestLink(null);
        }
      });

    return () => {
      cancelled = true;
    };
  }, [active]);

  const findings = report?.findings ?? [];
  const unverified = findings.filter((f) => !f.code_citation).length;
  const fabricated = report?.fabricated_citations_count ?? 0;
  const partialMixed =
    (orgProbe.status === "ok" && ssoProbe.status === "error") ||
    (orgProbe.status === "error" && ssoProbe.status === "ok");
  const denied =
    (orgProbe.status === "error" &&
      (orgProbe.code === 401 || orgProbe.code === 403)) ||
    (ssoProbe.status === "error" &&
      (ssoProbe.code === 401 || ssoProbe.code === 403));
  const anyError =
    orgProbe.status === "error" || ssoProbe.status === "error";

  return (
    <div className="states-view">
      <div className="states-head">
        <div>
          <h1 className="states-title">System states</h1>
          <p className="states-sub">
            Every state the app can surface — live where the backend allows,
            labeled where it doesn&apos;t.
          </p>
        </div>
        <span className="states-head-chip mono">
          {online ? "ONLINE" : "OFFLINE"}
        </span>
      </div>

      <div className="states-list">
        <Card
          num="01"
          mark="◌"
          markTone={busy ? "info" : "dim"}
          title="Loading"
          live={
            busy
              ? `${busy} running…`
              : orgProbe.status === "loading" || ssoProbe.status === "loading"
                ? "probe in flight…"
                : "idle"
          }
        >
          <div className="states-skeleton" aria-hidden="true">
            <span className="states-skel states-skel-title" />
            <span className="states-skel" />
            <span className="states-skel states-skel-short" />
          </div>
          <p className="states-desc">
            Skeleton rows while index, audit, or org data is in flight.
          </p>
        </Card>

        <Card
          num="02"
          mark="✓"
          markTone={report ? "ok" : "dim"}
          title="Empty — no findings"
          live={
            report
              ? findings.length === 0
                ? "0 drift — spec aligned"
                : `${findings.length} findings`
              : "no audit yet"
          }
        >
          <p className="states-desc">
            {report
              ? findings.length === 0
                ? `${report.total_spec_contracts} spec contracts · ${report.matched_contracts} matched — celebrated quietly, no confetti.`
                : "Findings present — see Drift findings."
              : "Run an audit to populate findings, contracts, and citations."}
          </p>
        </Card>

        <Card
          num="03"
          mark="×"
          markTone={error || anyError ? "err" : "dim"}
          title="Error — request failed"
          live={error ? "last audit error" : anyError ? "probe error" : "none"}
          action={
            onRunAudit ? (
              <button
                type="button"
                className="states-btn states-btn-err"
                onClick={onRunAudit}
              >
                Retry audit
              </button>
            ) : undefined
          }
        >
          <p className="states-desc states-desc-err">
            {error ??
              (orgProbe.status === "error"
                ? orgProbe.message
                : ssoProbe.status === "error"
                  ? ssoProbe.message
                  : "No error right now. Audit and API failures surface here with the server detail.")}
          </p>
        </Card>

        <Card
          num="04"
          mark="Δ"
          markTone={partialMixed ? "warn" : "dim"}
          title="Partial results"
          live={
            partialMixed
              ? "org ok · sso failed"
              : orgProbe.status === "ok" && ssoProbe.status === "ok"
                ? "all probes ok"
                : "n/a"
          }
        >
          <p className="states-desc">
            One data source failed while others loaded — the view renders what
            it has and marks the gap. Live demo: org profile and SSO status
            are probed independently.
          </p>
        </Card>

        <Card
          num="05"
          mark="◷"
          markTone={oldestLink !== null ? "warn" : "dim"}
          title="Stale evidence"
          live={
            linkCount > 0 && oldestLink !== null
              ? `${linkCount} links · oldest ${timeAgoMs(oldestLink)}`
              : linkCount === 0
                ? "no verified links"
                : "unavailable"
          }
        >
          <p className="states-desc">
            Evidence links carry <code>verified_at</code>; the freshness check
            (<code>attestline freshness</code>) re-resolves them and marks stale
            ones. No links verified yet — run an audit with citations.
          </p>
        </Card>

        <Card
          num="06"
          mark="○"
          markTone={unverified > 0 || fabricated > 0 ? "warn" : "dim"}
          title="Unverified claim"
          live={
            report
              ? `${unverified} uncited · ${fabricated} fabricated`
              : "no audit yet"
          }
        >
          <p className="states-desc">
            Spec statements with no matching contract are{" "}
            <strong>unproven, not failed</strong> — shown as ◌, never as drift.
            Fabricated citations count separately.
          </p>
        </Card>

        <Card
          num="07"
          mark="⊘"
          markTone={denied ? "err" : "dim"}
          title="Permission denied"
          live={
            denied
              ? `403/401 · ${who?.auth ?? "unknown"} cred`
              : who
                ? who.auth
                : "checking…"
          }
        >
          <p className="states-desc">
            {denied
              ? (orgProbe.status === "error" ? orgProbe.message : ssoProbe.status === "error" ? ssoProbe.message : "")
              : "Admin-only endpoints reject org keys with 403; member keys are scoped to their org. Live credential: " +
                (who?.auth ?? "unknown") +
                (who?.role ? ` (${who.role})` : "") +
                "."}
          </p>
        </Card>

        <Card
          num="08"
          mark="◍"
          markTone={online ? "ok" : "warn"}
          title="Connection failed"
          live={online ? "online" : "offline — read-only"}
        >
          <p className="states-desc">
            {online
              ? "Browser reports online. If the API is unreachable the same card appears with OFFLINE MODE · READ-ONLY and queued writes."
              : "OFFLINE MODE · READ-ONLY — cached data stays visible, writes queue until connectivity returns. This state is live: navigator.onLine says offline right now."}
          </p>
        </Card>

        <Card
          num="09"
          mark="✎"
          markTone={dirty ? "warn" : "dim"}
          title="Unsaved changes"
          live={dirty ? "spec edited since audit" : "clean"}
        >
          <p className="states-desc">
            {dirty
              ? "The spec changed after the last audit — findings may be stale. Re-run the audit to re-verify before publishing."
              : "Spec matches the last audited revision. Edits flip this state until the next audit."}
          </p>
          {dirty && onRunAudit && (
            <button
              type="button"
              className="states-btn states-btn-warn"
              onClick={onRunAudit}
            >
              Re-run audit
            </button>
          )}
        </Card>

        <Card
          num="10"
          mark="↻"
          markTone={rateLimited ? "err" : "dim"}
          title="Rate limited"
          live={rateLimited ? "429 seen" : "none seen"}
        >
          <p className="states-desc">
            The API enforces per-org rate limits and returns 429 with retry
            guidance; the client surfaces the wait and queued calls resume
            automatically. No 429 has been returned in this session.
          </p>
        </Card>
      </div>

      <p className="states-footer mono">
        state catalog · live signals: whoami · org · sso · artifacts ·{" "}
        {online ? "online" : "offline"} · audit state
      </p>
    </div>
  );
}
