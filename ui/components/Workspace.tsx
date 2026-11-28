"use client";

import { useCallback, useState } from "react";
import {
  generateChecklist,
  indexRepo,
  runDriftAudit,
} from "@/lib/api";
import type {
  DriftReport,
  EdgeCaseChecklist,
  RepoMap,
} from "@/lib/types";
import ContractsPane from "@/components/ContractsPane";
import FlagsView from "@/components/FlagsView";
import PublishView from "@/components/PublishView";
import ReadinessView from "@/components/ReadinessView";
import ReleaseNotesView from "@/components/ReleaseNotesView";
import RequirementsView from "@/components/RequirementsView";
import SpecPane, { type SpecTab } from "@/components/SpecPane";
import SummaryView from "@/components/SummaryView";
import TelemetryView from "@/components/TelemetryView";
import TicketsView from "@/components/TicketsView";

const DEFAULT_PRD = `# Order Service PRD

## Data Model
- \`Order\` in \`app/models.py\` with fields \`order_id: str\`, \`total_cents: int\`

## API Surface
- \`GET /orders/{order_id}\` returns an \`Order\`
`;

type View =
  | "workspace"
  | "requirements"
  | "readiness"
  | "notes"
  | "flags"
  | "telemetry"
  | "tickets"
  | "summary"
  | "publish";

function TurnstileMark() {
  return (
    <svg width="20" height="20" viewBox="0 0 24 24" aria-hidden="true">
      <rect x="3" y="4" width="2.5" height="16" fill="#B9F76B" />
      <rect x="8" y="7" width="13" height="2.5" fill="#F1F5EF" />
      <rect x="8" y="14.5" width="13" height="2.5" fill="#F1F5EF" />
    </svg>
  );
}

function repoLabel(repoRoot: string): string {
  const trimmed = repoRoot.replace(/\/+$/, "");
  if (trimmed === "" || trimmed === ".") return "workspace";
  return trimmed.split("/").pop() ?? trimmed;
}

export default function Workspace() {
  const [prdMarkdown, setPrdMarkdown] = useState(DEFAULT_PRD);
  const [repoRoot, setRepoRoot] = useState(".");
  const [prdPath, setPrdPath] = useState("PROJECT_SPEC.md");
  const [report, setReport] = useState<DriftReport | null>(null);
  const [repoMap, setRepoMap] = useState<RepoMap | null>(null);
  const [checklist, setChecklist] = useState<EdgeCaseChecklist | null>(null);
  const [busy, setBusy] = useState<"audit" | "checklist" | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [specTab, setSpecTab] = useState<SpecTab>("spec");
  const [view, setView] = useState<View>("workspace");
  const [auditedPrd, setAuditedPrd] = useState<string | null>(null);

  const runAudit = useCallback(async () => {
    setBusy("audit");
    setError(null);
    try {
      const [nextReport, nextMap] = await Promise.all([
        runDriftAudit({
          prd_markdown: prdMarkdown,
          repo_root: repoRoot,
          prd_path: prdPath,
        }),
        indexRepo(repoRoot),
      ]);
      setReport(nextReport);
      setRepoMap(nextMap);
      setAuditedPrd(prdMarkdown);
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : String(exc));
    } finally {
      setBusy(null);
    }
  }, [prdMarkdown, repoRoot, prdPath]);

  const runChecklist = useCallback(async () => {
    setBusy("checklist");
    setError(null);
    try {
      const next = await generateChecklist({
        prd_markdown: prdMarkdown,
        repo_root: repoRoot,
      });
      setChecklist(next);
      setView("workspace");
      setSpecTab("checklist");
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : String(exc));
    } finally {
      setBusy(null);
    }
  }, [prdMarkdown, repoRoot]);

  const goSpec = (tab: SpecTab) => {
    setView("workspace");
    setSpecTab(tab);
  };

  const dirty = report !== null && prdMarkdown !== auditedPrd;
  const score = report?.alignment_score.overall_score;
  const findingCount = report?.findings.length ?? 0;

  return (
    <div className="workspace-shell">
      <a className="skip-link" href="#main-workspace">
        Skip to workspace
      </a>

      <nav className="rail" aria-label="Workspace navigation">
        <div className="brand">
          <TurnstileMark />
          pmcursor
        </div>

        <div className="nav-sec">Workspace</div>
        <button
          type="button"
          className={`nav-item${view === "workspace" && specTab === "spec" ? " active" : ""}`}
          onClick={() => goSpec("spec")}
        >
          Living PRD
        </button>
        <button
          type="button"
          className={`nav-item${view === "workspace" && specTab === "findings" ? " active" : ""}`}
          onClick={() => goSpec("findings")}
        >
          Drift findings
          {findingCount > 0 ? (
            <span className="dot" aria-label={`${findingCount} open`} />
          ) : null}
        </button>
        <button
          type="button"
          className={`nav-item${view === "workspace" && specTab === "checklist" ? " active" : ""}`}
          onClick={() => goSpec("checklist")}
        >
          Edge cases
          {checklist ? (
            <span className="count">{checklist.total_items}</span>
          ) : null}
        </button>
        <button
          type="button"
          className={`nav-item${view === "requirements" ? " active" : ""}`}
          onClick={() => setView("requirements")}
        >
          Requirements
        </button>

        <div className="nav-sec">Verify</div>
        <button
          type="button"
          className={`nav-item${view === "flags" ? " active" : ""}`}
          onClick={() => setView("flags")}
        >
          Flag verification
        </button>
        <button
          type="button"
          className={`nav-item${view === "telemetry" ? " active" : ""}`}
          onClick={() => setView("telemetry")}
        >
          Telemetry verification
        </button>
        <button
          type="button"
          className={`nav-item${view === "tickets" ? " active" : ""}`}
          onClick={() => setView("tickets")}
        >
          Ticket audit
        </button>
        <button
          type="button"
          className={`nav-item${view === "summary" ? " active" : ""}`}
          onClick={() => setView("summary")}
        >
          PM summary
        </button>

        <div className="nav-sec">Release</div>
        <button
          type="button"
          className={`nav-item${view === "readiness" ? " active" : ""}`}
          onClick={() => setView("readiness")}
        >
          Readiness
        </button>
        <button
          type="button"
          className={`nav-item${view === "notes" ? " active" : ""}`}
          onClick={() => setView("notes")}
        >
          Release notes
        </button>
        <button
          type="button"
          className={`nav-item${view === "publish" ? " active" : ""}`}
          onClick={() => setView("publish")}
        >
          Publish
        </button>

        <div className="nav-sec">Repository</div>
        <label className="rail-field">
          Repo root
          <input
            type="text"
            value={repoRoot}
            onChange={(event) => setRepoRoot(event.target.value)}
            placeholder="."
          />
        </label>
        <label className="rail-field">
          Spec path
          <input
            type="text"
            value={prdPath}
            onChange={(event) => setPrdPath(event.target.value)}
            placeholder="PROJECT_SPEC.md"
          />
        </label>
        {repoMap ? (
          <div className="rail-meta">
            {repoMap.indexed_files.length} files indexed
          </div>
        ) : (
          <div className="rail-meta">not indexed</div>
        )}

        <div className="rail-footer">pmcursor · ui 0.3.0 · api v1</div>
      </nav>

      <div className="main">
        <header className="topbar">
          <span>
            <span className="crumb-strong">{repoLabel(repoRoot)}</span>
            {" / "}
            {view === "workspace" ? prdPath : view}
          </span>
          {report ? (
            <span className={`chip status-${report.status.toLowerCase()}`}>
              {report.status}
            </span>
          ) : null}
          {report && report.fabricated_citations_count > 0 ? (
            <span className="chip b">
              {report.fabricated_citations_count} fabricated
            </span>
          ) : null}
          {dirty ? <span className="chip d">unsaved edits</span> : null}
          {report && score !== undefined ? (
            <span className="score">
              <small>alignment</small>
              <b className={score >= 90 ? "ok" : undefined}>{score}</b>
              <small>/100</small>
            </span>
          ) : (
            <span className="score">
              <small>run an audit to populate</small>
            </span>
          )}
          <button
            type="button"
            className="btn ghost"
            disabled={busy !== null}
            onClick={() => void runChecklist()}
          >
            {busy === "checklist" ? "Generating…" : "Edge-case checklist"}
          </button>
          <button
            type="button"
            className="btn"
            disabled={busy !== null}
            onClick={() => void runAudit()}
          >
            {busy === "audit" ? "Auditing…" : "Run audit"}
          </button>
        </header>

        {error ? (
          <p className="error-banner" role="alert">
            {error}
          </p>
        ) : null}

        <main id="main-workspace" className="split">
          {view === "workspace" ? (
            <>
              <SpecPane
                prdMarkdown={prdMarkdown}
                onPrdChange={setPrdMarkdown}
                report={report}
                checklist={checklist}
                activeTab={specTab}
                onTabChange={setSpecTab}
              />
              <ContractsPane repoMap={repoMap} />
            </>
          ) : null}
          {view === "requirements" ? (
            <RequirementsView prdMarkdown={prdMarkdown} report={report} />
          ) : null}
          {view === "readiness" ? (
            <ReadinessView repoRoot={repoRoot} prdPath={prdPath} />
          ) : null}
          {view === "notes" ? (
            <ReleaseNotesView
              repoRoot={repoRoot}
              prdPath={prdPath}
              prdMarkdown={prdMarkdown}
            />
          ) : null}
          {view === "flags" ? (
            <FlagsView repoRoot={repoRoot} prdMarkdown={prdMarkdown} />
          ) : null}
          {view === "telemetry" ? (
            <TelemetryView repoRoot={repoRoot} />
          ) : null}
          {view === "tickets" ? (
            <TicketsView repoRoot={repoRoot} />
          ) : null}
          {view === "summary" ? (
            <SummaryView
              repoRoot={repoRoot}
              prdPath={prdPath}
              prdMarkdown={prdMarkdown}
            />
          ) : null}
          {view === "publish" ? <PublishView /> : null}
        </main>
      </div>
    </div>
  );
}
