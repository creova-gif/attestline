"use client";

import { useCallback, useEffect, useState } from "react";
import { listArtifacts } from "@/lib/api";
import type {
  ArtifactView,
  DriftFinding,
  DriftReport,
  SeverityLevel,
} from "@/lib/types";

const SEVERITY_DOT: Record<SeverityLevel, string> = {
  critical: "var(--pmc-red-strong)",
  high: "var(--pmc-amber)",
  medium: "var(--pmc-amber)",
  low: "var(--pmc-steel)",
};

const HANDOFF_LABEL: Record<string, string> = {
  dispatched: "handed to engineering",
  approval_denied: "approval denied",
  policy_denied: "rejected by gateway policy",
  budget_exceeded: "over gateway budget",
  gateway_error: "gateway reported an error",
  unreachable: "gateway unreachable",
};

const HANDOFF_TONE: Record<string, string> = {
  dispatched: "ok",
  approval_denied: "bad",
  policy_denied: "bad",
  budget_exceeded: "warn",
  gateway_error: "bad",
  unreachable: "warn",
};

type HandoffAttrs = {
  status?: string;
  gateway?: string;
  detail?: string;
  at?: string;
};

function handoffOf(artifact: ArtifactView): HandoffAttrs | null {
  const raw = artifact.attrs["handoff"];
  if (raw && typeof raw === "object") return raw as HandoffAttrs;
  return null;
}

function plainFinding(f: DriftFinding): string {
  const ref = f.spec_reference;
  switch (f.category) {
    case "missing_model":
      return `The spec describes ${ref}, but nothing in the code implements it.`;
    case "missing_field":
      return `${ref} is declared in the spec but missing from the code.`;
    case "type_mismatch":
      return `${ref} — the code uses a different type than the spec says.`;
    case "method_mismatch":
      return `${ref} responds differently than the spec promises.`;
    case "missing_route":
      return `The spec promises ${ref}, but no endpoint implements it.`;
    case "missing_telemetry":
      return `The spec requires tracking ${ref}; nothing emits it.`;
    case "telemetry_property_mismatch":
      return `${ref} is emitted, but missing properties the spec requires.`;
    case "fabricated_citation":
      return `The spec cites ${ref}, which does not exist — likely fabricated.`;
    case "unindexed_adr":
      return `The spec references ${ref}, which is not in the repo's ADR index.`;
    default:
      return `The spec and code disagree on ${ref}.`;
  }
}

function verdictHeadline(report: DriftReport): string {
  const n = report.findings.length;
  if (n === 0 && report.fabricated_citations_count === 0) {
    return "Your spec matches the code.";
  }
  const claims = n === 1 ? "1 claim" : `${n} claims`;
  return `${claims} in your spec no longer match the code.`;
}

function stamp(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export default function StatusView({
  active,
  report,
  auditBusy,
  onRunAudit,
  onOpenFindings,
  onOpenArtifacts,
  prdPath,
}: {
  active: boolean;
  report: DriftReport | null;
  auditBusy: boolean;
  onRunAudit: () => void;
  onOpenFindings: () => void;
  onOpenArtifacts: () => void;
  prdPath: string;
}) {
  const [requirements, setRequirements] = useState<ArtifactView[] | null>(null);
  const [releases, setReleases] = useState<ArtifactView[] | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [loadedOnce, setLoadedOnce] = useState(false);

  const load = useCallback(async () => {
    setLoadError(null);
    try {
      const [reqs, rels] = await Promise.all([
        listArtifacts({ kind: "requirement" }),
        listArtifacts({ kind: "release" }),
      ]);
      const byNewest = (a: ArtifactView, b: ArtifactView) =>
        b.updated_at.localeCompare(a.updated_at);
      setRequirements([...reqs.artifacts].sort(byNewest));
      setReleases([...rels.artifacts].sort(byNewest));
    } catch (exc) {
      setLoadError(exc instanceof Error ? exc.message : String(exc));
    } finally {
      setLoadedOnce(true);
    }
  }, []);

  useEffect(() => {
    if (active && !loadedOnce) void load();
  }, [active, loadedOnce, load]);

  const findings = report?.findings ?? [];
  const fabricated = report?.fabricated_citations_count ?? 0;
  const score = report?.alignment_score.overall_score ?? 0;

  return (
    <section className="pane-spec" aria-labelledby="status-heading">
      <div className="pane-head">
        <h2 id="status-heading" className="sr-only">
          Status
        </h2>
        <span className="tab on">Status</span>
        <span className="meta-right">plain-language answers</span>
      </div>

      <div className="scroll">
        {loadError ? (
          <p className="error-banner" role="alert">
            {loadError}
          </p>
        ) : null}

        <div className="dash-grid">
          <div className="dash-col-main">
            <div className="dash-hero">
          <div className="dash-hero-body">
            <span className="dash-eyebrow">is your spec still true?</span>
            {!report ? (
              <>
                <h3 className="dash-title">
                  {auditBusy
                    ? "Checking every claim against the code…"
                    : "No check has run yet."}
                </h3>
                <p className="dash-meta">
                  {auditBusy
                    ? "Indexing the repo and verifying each cited contract."
                    : `Run a check on ${prdPath} to see whether the spec still matches the code.`}
                </p>
                <div className="dash-hero-chips">
                  <button
                    type="button"
                    className="dash-action primary"
                    onClick={onRunAudit}
                    disabled={auditBusy}
                  >
                    {auditBusy ? "Checking…" : "Check my spec"}
                  </button>
                </div>
              </>
            ) : (
              <>
                <h3 className="dash-title">{verdictHeadline(report)}</h3>
                <p className="dash-meta">
                  spec-health {score}/100 · {findings.length}{" "}
                  {findings.length === 1 ? "finding" : "findings"}
                  {fabricated > 0
                    ? ` · the spec cites ${fabricated === 1 ? "a file" : `${fabricated} files`} that ${
                        fabricated === 1 ? "does" : "do"
                      } not exist`
                    : ""}
                </p>
                <div className="dash-hero-chips">
                  <button
                    type="button"
                    className="dash-action"
                    onClick={onRunAudit}
                    disabled={auditBusy}
                  >
                    {auditBusy ? "Re-checking…" : "Re-check"}
                  </button>
                </div>
              </>
            )}
          </div>
        </div>

            <div className="dash-card">
              <div className="dash-card-head">
                <span className="dash-eyebrow">what changed</span>
            {findings.length > 0 ? (
              <button type="button" className="dash-viewall" onClick={onOpenFindings}>
                all {findings.length}
              </button>
            ) : null}
          </div>
          {findings.length === 0 ? (
            <p className="empty-note">
              {report
                ? "Nothing — every claim in the spec is still true."
                : "Run a check to see what drifted."}
            </p>
          ) : (
            <>
              {findings.slice(0, 8).map((f, i) => (
                <button
                  key={`${f.category}-${f.spec_reference}-${i}`}
                  type="button"
                  className="dash-finding"
                  onClick={onOpenFindings}
                >
                  <span
                    className="dash-finding-dot"
                    style={{ background: SEVERITY_DOT[f.severity] }}
                  />
                  <span className="dash-finding-msg">{plainFinding(f)}</span>
                  {f.code_citation ? (
                    <span className="dash-finding-cite mono">{f.code_citation}</span>
                  ) : null}
                </button>
              ))}
            </>
          )}
        </div>

        <div className="dash-card">
          <div className="dash-card-head">
            <span className="dash-eyebrow">where your requirements went</span>
            {requirements && requirements.length > 8 ? (
              <button type="button" className="dash-viewall" onClick={onOpenArtifacts}>
                all {requirements.length}
              </button>
            ) : null}
          </div>
          {requirements === null ? (
            <p className="empty-note">Loading…</p>
          ) : requirements.length === 0 ? (
            <p className="empty-note">
              No requirements yet — seed a demo workspace or create one under
              Artifacts.
            </p>
          ) : (
            <>
              {requirements.slice(0, 8).map((art) => {
                const handoff = handoffOf(art);
                const status = handoff?.status;
                const label = status
                  ? (HANDOFF_LABEL[status] ?? status.replaceAll("_", " "))
                  : "not handed off";
                const tone = status ? (HANDOFF_TONE[status] ?? "warn") : "warn";
                return (
                  <button
                    key={art.artifact_id}
                    type="button"
                    className="dash-finding"
                    onClick={onOpenArtifacts}
                  >
                    <span className="dash-finding-req mono">{art.artifact_id}</span>
                    <span className="dash-finding-msg">{art.title}</span>
                    <span
                      className={`dash-chip ${tone} mono`}
                      title={handoff?.detail ?? undefined}
                    >
                      {label}
                      {status === "dispatched" && handoff?.gateway
                        ? ` · ${handoff.gateway}`
                        : ""}
                    </span>
                  </button>
                );
              })}
            </>
          )}
        </div>

        <div className="dash-card">
          <div className="dash-card-head">
            <span className="dash-eyebrow">what shipped</span>
            {releases && releases.length > 5 ? (
              <button type="button" className="dash-viewall" onClick={onOpenArtifacts}>
                all {releases.length}
              </button>
            ) : null}
          </div>
          {releases === null ? (
            <p className="empty-note">Loading…</p>
          ) : releases.length === 0 ? (
            <p className="empty-note">Nothing marked shipped yet.</p>
          ) : (
            <>
              {releases.slice(0, 5).map((art) => (
                <button
                  key={art.artifact_id}
                  type="button"
                  className="dash-finding"
                  onClick={onOpenArtifacts}
                >
                  <span className="dash-finding-req mono">{art.artifact_id}</span>
                  <span className="dash-finding-msg">{art.title}</span>
                  <span className="dash-finding-cite mono">{stamp(art.created_at)}</span>
                </button>
              ))}
            </>
          )}
        </div>
          </div>
        </div>
      </div>
    </section>
  );
}
