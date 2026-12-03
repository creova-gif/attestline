"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  ApiError,
  generateChecklist,
  getWhoAmI,
  indexRepo,
  runDriftAudit,
  setOrgKey,
} from "@/lib/api";
import type {
  DriftReport,
  EdgeCaseChecklist,
  RepoMap,
  WhoAmI,
} from "@/lib/types";
import ApiAccessView from "@/components/ApiAccessView";
import ArtifactsView from "@/components/ArtifactsView";
import AuditLogView from "@/components/AuditLogView";
import BillingView from "@/components/BillingView";
import DashboardView from "@/components/DashboardView";
import SignInView from "@/components/SignInView";
import ContractsPane from "@/components/ContractsPane";
import FlagsView from "@/components/FlagsView";
import FederationView from "@/components/FederationView";
import OnboardingView from "@/components/OnboardingView";
import OrganizationsView from "@/components/OrganizationsView";
import PublishView from "@/components/PublishView";
import ScopeCoverageView from "@/components/ScopeCoverageView";
import RepairView from "@/components/RepairView";
import SecurityView from "@/components/SecurityView";
import ReadinessView from "@/components/ReadinessView";
import GateChecklistView from "@/components/GateChecklistView";
import ReleaseNotesView from "@/components/ReleaseNotesView";
import RequirementsView from "@/components/RequirementsView";
import SpecPane, { type SpecTab } from "@/components/SpecPane";
import SummaryView from "@/components/SummaryView";
import AgentView from "@/components/AgentView";
import TelemetryView from "@/components/TelemetryView";
import VerificationHistoryView from "@/components/VerificationHistoryView";
import EvidenceInspectorView from "@/components/EvidenceInspectorView";
import IntegrationsView from "@/components/IntegrationsView";
import ContractExplorerView from "@/components/ContractExplorerView";
import TicketsView from "@/components/TicketsView";

const DEFAULT_PRD = `# Order Service PRD

## Data Model
- \`Order\` in \`app/models.py\` with fields \`order_id: str\`, \`total_cents: int\`

## API Surface
- \`GET /orders/{order_id}\` returns an \`Order\`
`;

type View =
  | "dashboard"
  | "agent"
  | "workspace"
  | "evidence"
  | "onboarding"
  | "requirements"
  | "artifacts"
  | "readiness"
  | "gate-checklist"
  | "scope-coverage"
  | "notes"
  | "contracts"
  | "flags"
  | "telemetry"
  | "history"
  | "repair"
  | "federation"
  | "tickets"
  | "summary"
  | "publish"
  | "audit-log"
  | "security"
  | "integrations"
  | "api-access"
  | "billing"
  | "organizations"
  | "sign-in";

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
  const [view, setView] = useState<View>("dashboard");
  const [auditedPrd, setAuditedPrd] = useState<string | null>(null);
  const [showOnboard, setShowOnboard] = useState(false);
  const [importNote, setImportNote] = useState<string | null>(null);
  // Public deployments (PMCURSOR_UI_PUBLIC) send no deployment credential —
  // a 401 here means the browser must sign in before anything else works.
  const [authGate, setAuthGate] = useState(false);
  const [who, setWho] = useState<WhoAmI | null>(null);

  useEffect(() => {
    getWhoAmI()
      .then((identity) => {
        setWho(identity);
        setAuthGate(false);
      })
      .catch((exc) => {
        if (exc instanceof ApiError && exc.status === 401) {
          setAuthGate(true);
        }
      });
  }, []);

  useEffect(() => {
    try {
      if (window.localStorage.getItem("pmc.onboarded") !== "1") {
        setShowOnboard(true);
      }
    } catch {
      // localStorage unavailable — show onboarding anyway
      setShowOnboard(true);
    }
  }, []);

  // GitHub OAuth callback lands on /workspace with the credential in the URL
  // fragment (#sso_token= / #sso_pre= / #sso_error=). Consume it here, hand
  // any pending state to the API access view via sessionStorage, and scrub
  // the fragment so tokens never linger in history or get re-read.
  useEffect(() => {
    const hash = window.location.hash;
    if (hash.length <= 1) return;
    const params = new URLSearchParams(hash.slice(1));
    const token = params.get("sso_token");
    const pre = params.get("sso_pre");
    const ssoError = params.get("sso_error");
    if (!token && !pre && !ssoError) return;
    const scrub = () =>
      window.history.replaceState(
        null,
        "",
        window.location.pathname + window.location.search,
      );
    // Bind the handoff to a tab that actually initiated sign-in — a planted
    // #sso_token link opened in a fresh tab carries no expect flag and must
    // be dropped, not stored as the visitor's credential.
    let expected = false;
    try {
      expected =
        window.sessionStorage.getItem("pmcursor_sso_expect") === "1";
      window.sessionStorage.removeItem("pmcursor_sso_expect");
    } catch {
      expected = false;
    }
    if (!expected) {
      scrub();
      setError(
        "That sign-in link didn't come from this browser — " +
          "use “Sign in with GitHub” to start again.",
      );
      return;
    }
    try {
      if (token) setOrgKey(token);
      if (pre) window.sessionStorage.setItem("pmcursor_sso_pre", pre);
      if (ssoError)
        window.sessionStorage.setItem("pmcursor_sso_error", ssoError);
    } catch {
      setError(
        "Sign-in completed, but your browser could not store it — " +
          "check private-mode or storage settings and try again.",
      );
    }
    scrub();
    setView("sign-in");
  }, []);

  const onboardRef = useRef<HTMLDivElement>(null);
  const prevFocusRef = useRef<HTMLElement | null>(null);

  useEffect(() => {
    if (!showOnboard) return;
    prevFocusRef.current = document.activeElement as HTMLElement | null;
    onboardRef.current?.focus();
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") dismissOnboard();
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [showOnboard]);

  const dismissOnboard = () => {
    setShowOnboard(false);
    try {
      window.localStorage.setItem("pmc.onboarded", "1");
    } catch {
      // ignore
    }
    prevFocusRef.current?.focus();
  };

  const importSpec = (file: File) => {
    const reader = new FileReader();
    reader.onload = () => {
      if (typeof reader.result === "string") {
        setPrdMarkdown(reader.result);
        setPrdPath(file.name);
        setImportNote(`imported ${file.name} — buffer replaced`);
      }
    };
    reader.onerror = () => {
      setImportNote(`could not read ${file.name}`);
    };
    reader.readAsText(file);
  };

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

  const [paletteOpen, setPaletteOpen] = useState(false);
  const [paletteQuery, setPaletteQuery] = useState("");

  const paletteCommands = [
    { label: "Dashboard", run: () => setView("dashboard") },
    { label: "PM agent", run: () => setView("agent") },
    { label: "Onboarding", run: () => setView("onboarding") },
    { label: "Living PRD", run: () => goSpec("spec") },
    { label: "Requirements", run: () => setView("requirements") },
    { label: "Drift findings", run: () => goSpec("findings") },
    { label: "Evidence inspector", run: () => setView("evidence") },
    { label: "Edge cases", run: () => goSpec("checklist") },
    { label: "Artifacts", run: () => setView("artifacts") },
    { label: "Contract explorer", run: () => setView("contracts") },
    { label: "Flag verification", run: () => setView("flags") },
    { label: "Telemetry verification", run: () => setView("telemetry") },
    { label: "Verification history", run: () => setView("history") },
    { label: "Citation repair", run: () => setView("repair") },
    { label: "Federation", run: () => setView("federation") },
    { label: "Ticket audit", run: () => setView("tickets") },
    { label: "PM summary", run: () => setView("summary") },
    { label: "Readiness", run: () => setView("readiness") },
    { label: "Gate checklist", run: () => setView("gate-checklist") },
    { label: "Scope coverage", run: () => setView("scope-coverage") },
    { label: "Release notes", run: () => setView("notes") },
    { label: "Publish", run: () => setView("publish") },
    { label: "Organizations", run: () => setView("organizations") },
    { label: "Billing", run: () => setView("billing") },
    { label: "Audit log", run: () => setView("audit-log") },
    { label: "API access", run: () => setView("api-access") },
    { label: "Security", run: () => setView("security") },
    { label: "Integrations", run: () => setView("integrations") },
    { label: "Sign in", run: () => setView("sign-in") },
  ];

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setPaletteOpen((open) => !open);
      } else if (event.key === "Escape") {
        setPaletteOpen(false);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const paletteResults = paletteCommands.filter((command) =>
    command.label.toLowerCase().includes(paletteQuery.trim().toLowerCase()),
  );

  const fileRef = useRef<HTMLInputElement>(null);

  const dirty = report !== null && prdMarkdown !== auditedPrd;
  const score = report?.alignment_score.overall_score;
  const findingCount = report?.findings.length ?? 0;

  if (authGate) {
    return (
      <div className="workspace-shell">
        <div className="main">
          <SignInView
            active
            onSignedIn={() => {
              setAuthGate(false);
              setView("sign-in");
              void getWhoAmI()
                .then(setWho)
                .catch(() => setWho(null));
            }}
          />
        </div>
      </div>
    );
  }

  return (
    <div className="workspace-shell">
      <a className="skip-link" href="#main-workspace">
        Skip to workspace
      </a>

      <nav className="rail" aria-label="Workspace navigation">
        <div className="brand">
          <TurnstileMark />
          <span className="brand-txt">
            pmcursor
            {who?.org_id ? (
              <span className="brand-org mono">{who.org_id}</span>
            ) : null}
          </span>
        </div>

        <div className="nav-sec">Agent</div>
        <button
          type="button"
          className={`nav-item${view === "agent" ? " active" : ""}`}
          onClick={() => setView("agent")}
        >
          PM agent
        </button>

        <div className="nav-sec">Workspace</div>
        <button
          type="button"
          className={`nav-item${view === "dashboard" ? " active" : ""}`}
          onClick={() => setView("dashboard")}
        >
          Dashboard
          {report && report.findings.length > 0 ? (
            <span className="count">{report.findings.length}</span>
          ) : null}
        </button>
        <button
          type="button"
          className={`nav-item${view === "onboarding" ? " active" : ""}`}
          onClick={() => setView("onboarding")}
        >
          Onboarding
        </button>
        <button
          type="button"
          className={`nav-item${view === "workspace" && specTab === "spec" ? " active" : ""}`}
          onClick={() => goSpec("spec")}
        >
          Living PRD
        </button>
        <button
          type="button"
          className={`nav-item${view === "requirements" ? " active" : ""}`}
          onClick={() => setView("requirements")}
        >
          Requirements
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
          className={`nav-item${view === "evidence" ? " active" : ""}`}
          onClick={() => setView("evidence")}
        >
          Evidence inspector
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
          className={`nav-item${view === "artifacts" ? " active" : ""}`}
          onClick={() => setView("artifacts")}
        >
          Artifacts
        </button>

        <div className="nav-sec">Verify</div>
        <button
          type="button"
          className={`nav-item${view === "contracts" ? " active" : ""}`}
          onClick={() => setView("contracts")}
        >
          Contract explorer
        </button>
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
          className={`nav-item${view === "history" ? " active" : ""}`}
          onClick={() => setView("history")}
        >
          Verification history
        </button>
        <button
          type="button"
          className={`nav-item${view === "repair" ? " active" : ""}`}
          onClick={() => setView("repair")}
        >
          Citation repair
        </button>
        <button
          type="button"
          className={`nav-item${view === "federation" ? " active" : ""}`}
          onClick={() => setView("federation")}
        >
          Federation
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
          className={`nav-item${view === "gate-checklist" ? " active" : ""}`}
          onClick={() => setView("gate-checklist")}
        >
          Gate checklist
        </button>
        <button
          type="button"
          className={`nav-item${view === "scope-coverage" ? " active" : ""}`}
          onClick={() => setView("scope-coverage")}
        >
          Scope coverage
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

        <div className="nav-sec">Organization</div>
        <button
          type="button"
          className={`nav-item${view === "organizations" ? " active" : ""}`}
          onClick={() => setView("organizations")}
        >
          Organizations
        </button>
        <button
          type="button"
          className={`nav-item${view === "billing" ? " active" : ""}`}
          onClick={() => setView("billing")}
        >
          Billing
        </button>
        <button
          type="button"
          className={`nav-item${view === "audit-log" ? " active" : ""}`}
          onClick={() => setView("audit-log")}
        >
          Audit log
        </button>
        <button
          type="button"
          className={`nav-item${view === "api-access" ? " active" : ""}`}
          onClick={() => setView("api-access")}
        >
          API access
        </button>
        <button
          type="button"
          className={`nav-item${view === "security" ? " active" : ""}`}
          onClick={() => setView("security")}
        >
          Security
        </button>
        <button
          type="button"
          className={`nav-item${view === "integrations" ? " active" : ""}`}
          onClick={() => setView("integrations")}
        >
          Integrations
        </button>
        <button
          type="button"
          className={`nav-item${view === "sign-in" ? " active" : ""}`}
          onClick={() => setView("sign-in")}
        >
          Sign in
        </button>

        <div className="nav-sec">Repositories</div>
        <div className="rail-meta">
          {repoLabel(repoRoot)}
          {who?.org_id ? ` · ${who.org_id}` : ""}
        </div>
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
        <button
          type="button"
          className="nav-item"
          onClick={() => fileRef.current?.click()}
        >
          Import spec file…
        </button>
        <input
          ref={fileRef}
          type="file"
          accept=".md,.markdown,.mdx,text/markdown"
          style={{ display: "none" }}
          onChange={(e) => {
            const file = e.target.files?.[0];
            if (file) importSpec(file);
            e.target.value = "";
          }}
        />
        {repoMap ? (
          <div className="rail-meta">
            {repoMap.indexed_files.length} files indexed
          </div>
        ) : (
          <div className="rail-meta">not indexed</div>
        )}
        {importNote ? <div className="rail-meta">{importNote}</div> : null}

        <button
          type="button"
          className="nav-item"
          onClick={() => setShowOnboard(true)}
        >
          Setup guide
        </button>

        <button
          type="button"
          className="nav-item cmdk-trigger"
          onClick={() => setPaletteOpen(true)}
        >
          Search / commands
          <span className="count">⌘K</span>
        </button>

        <div className="rail-footer">pmcursor · ui 0.3.0 · api v1</div>
      </nav>

      {paletteOpen ? (
        <div
          className="cmdk-overlay"
          role="dialog"
          aria-modal="true"
          aria-label="Command palette"
          onClick={(event) => {
            if (event.target === event.currentTarget) setPaletteOpen(false);
          }}
        >
          <div className="cmdk-card">
            <input
              className="cmdk-input"
              type="text"
              placeholder="Search / commands"
              value={paletteQuery}
              onChange={(event) => setPaletteQuery(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === "Enter" && paletteResults[0]) {
                  paletteResults[0].run();
                  setPaletteOpen(false);
                  setPaletteQuery("");
                }
              }}
              autoFocus
            />
            <div className="cmdk-list" role="listbox">
              {paletteResults.length === 0 ? (
                <p className="empty-note">No matching commands.</p>
              ) : (
                paletteResults.slice(0, 12).map((command) => (
                  <button
                    key={command.label}
                    type="button"
                    role="option"
                    aria-selected="false"
                    className="cmdk-item"
                    onClick={() => {
                      command.run();
                      setPaletteOpen(false);
                      setPaletteQuery("");
                    }}
                  >
                    {command.label}
                  </button>
                ))
              )}
            </div>
          </div>
        </div>
      ) : null}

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
          {/* All views stay mounted (display:contents/none) so per-view form
              state — publish drafts, ticket fields, diffs — survives
              navigation between surfaces. */}
          <div style={{ display: view === "agent" ? "contents" : "none" }}>
            <AgentView
              repoRoot={repoRoot}
              prdPath={prdPath}
              prdMarkdown={prdMarkdown}
            />
          </div>
          <div
            style={{ display: view === "onboarding" ? "contents" : "none" }}
          >
            <OnboardingView active={view === "onboarding"} />
          </div>
          <div
            style={{ display: view === "dashboard" ? "contents" : "none" }}
          >
            <DashboardView
              report={dirty ? null : report}
              auditBusy={busy === "audit"}
              onRunAudit={() => void runAudit()}
              onOpenFindings={() => goSpec("findings")}
              onOpenSpec={() => goSpec("spec")}
              repoRoot={repoRoot}
              prdPath={prdPath}
            />
          </div>
          <div
            style={{ display: view === "workspace" ? "contents" : "none" }}
          >
            <SpecPane
              prdMarkdown={prdMarkdown}
              onPrdChange={setPrdMarkdown}
              report={report}
              checklist={checklist}
              activeTab={specTab}
              onTabChange={setSpecTab}
            />
            <ContractsPane repoMap={repoMap} />
          </div>
          <div
            style={{ display: view === "requirements" ? "contents" : "none" }}
          >
            {/* Stale audit + edited buffer must not mark new reqs verified —
                pass no report until the audit matches the buffer. */}
            <RequirementsView
              prdMarkdown={prdMarkdown}
              report={dirty ? null : report}
            />
          </div>
          <div style={{ display: view === "evidence" ? "contents" : "none" }}>
            <EvidenceInspectorView
              repoRoot={repoRoot}
              report={dirty ? null : report}
            />
          </div>
          <div style={{ display: view === "artifacts" ? "contents" : "none" }}>
            <ArtifactsView repoRoot={repoRoot} />
          </div>
          <div style={{ display: view === "readiness" ? "contents" : "none" }}>
            <ReadinessView
              repoRoot={repoRoot}
              prdPath={prdPath}
              report={report}
              onOpenPublish={() => setView("publish")}
            />
          </div>
          <div style={{ display: view === "gate-checklist" ? "contents" : "none" }}>
            <GateChecklistView
              repoRoot={repoRoot}
              prdMarkdown={prdMarkdown}
              report={dirty ? null : report}
            />
          </div>
          <div style={{ display: view === "scope-coverage" ? "contents" : "none" }}>
            <ScopeCoverageView repoRoot={repoRoot} prdMarkdown={prdMarkdown} />
          </div>
          <div style={{ display: view === "notes" ? "contents" : "none" }}>
            <ReleaseNotesView
              repoRoot={repoRoot}
              prdPath={prdPath}
              prdMarkdown={prdMarkdown}
            />
          </div>
          <div style={{ display: view === "contracts" ? "contents" : "none" }}>
            <ContractExplorerView repoRoot={repoRoot} repoMap={repoMap} />
          </div>
          <div style={{ display: view === "flags" ? "contents" : "none" }}>
            <FlagsView repoRoot={repoRoot} prdMarkdown={prdMarkdown} />
          </div>
          <div style={{ display: view === "telemetry" ? "contents" : "none" }}>
            <TelemetryView repoRoot={repoRoot} prdMarkdown={prdMarkdown} />
          </div>
          <div style={{ display: view === "history" ? "contents" : "none" }}>
            <VerificationHistoryView />
          </div>
          <div style={{ display: view === "repair" ? "contents" : "none" }}>
            <RepairView
              repoRoot={repoRoot}
              prdPath={prdPath}
              prdMarkdown={prdMarkdown}
              onApplied={setPrdMarkdown}
            />
          </div>
          <div style={{ display: view === "federation" ? "contents" : "none" }}>
            <FederationView prdMarkdown={prdMarkdown} prdPath={prdPath} />
          </div>
          <div style={{ display: view === "tickets" ? "contents" : "none" }}>
            <TicketsView repoRoot={repoRoot} />
          </div>
          <div style={{ display: view === "summary" ? "contents" : "none" }}>
            <SummaryView
              repoRoot={repoRoot}
              prdPath={prdPath}
              prdMarkdown={prdMarkdown}
            />
          </div>
          <div style={{ display: view === "publish" ? "contents" : "none" }}>
            <PublishView report={dirty ? null : report} />
          </div>
          <div style={{ display: view === "audit-log" ? "contents" : "none" }}>
            <AuditLogView />
          </div>
          <div style={{ display: view === "security" ? "contents" : "none" }}>
            <SecurityView
              active={view === "security"}
              onOpenAuditLog={() => setView("audit-log")}
              onOpenApiAccess={() => setView("api-access")}
            />
          </div>
          <div
            style={{ display: view === "integrations" ? "contents" : "none" }}
          >
            <IntegrationsView
              active={view === "integrations"}
              onOpenApiAccess={() => setView("api-access")}
            />
          </div>
          <div
            style={{ display: view === "api-access" ? "contents" : "none" }}
          >
            <ApiAccessView
              active={view === "api-access"}
              onOpenSignIn={() => setView("sign-in")}
            />
          </div>
          <div
            style={{ display: view === "organizations" ? "contents" : "none" }}
          >
            <OrganizationsView
              active={view === "organizations"}
              onNavigate={(v) => setView(v)}
            />
          </div>
          <div style={{ display: view === "billing" ? "contents" : "none" }}>
            <BillingView />
          </div>
          <div style={{ display: view === "sign-in" ? "contents" : "none" }}>
            <SignInView active={view === "sign-in"} />
          </div>
        </main>
      </div>

      {showOnboard ? (
        <div
          className="onboard-backdrop"
          role="dialog"
          aria-modal="true"
          aria-labelledby="onboard-heading"
          onClick={(e) => {
            if (e.target === e.currentTarget) dismissOnboard();
          }}
        >
          <div className="onboard" ref={onboardRef} tabIndex={-1}>
            <p className="onb-eyebrow mono">FIRST RUN · SETUP</p>
            <h2 id="onboard-heading" className="onb-title">
              Verify your spec in <span className="signal">3 steps</span>
            </h2>
            <p className="onb-sub">
              PMCursor audits a spec against the contracts it finds in a
              repository — including whether its citations are real.
            </p>

            <div className="welcome-steps">
              <div className="welcome-step">
                <span className="welcome-num mono">01</span>
                <span className="welcome-step-title">Connect repo</span>
                <span className="welcome-step-sub">
                  set Repo root in the rail
                </span>
              </div>
              <span className="welcome-arrow mono" aria-hidden="true">
                →
              </span>
              <div className="welcome-step">
                <span className="welcome-num mono">02</span>
                <span className="welcome-step-title">Load a spec</span>
                <span className="welcome-step-sub">
                  Living PRD buffer or import .md
                </span>
              </div>
              <span className="welcome-arrow mono" aria-hidden="true">
                →
              </span>
              <div className="welcome-step">
                <span className="welcome-num mono">03</span>
                <span className="welcome-step-title">Run the audit</span>
                <span className="welcome-step-sub">
                  drift report @ HEAD
                </span>
              </div>
            </div>

            <div className="onboard-actions">
              <button
                type="button"
                className="btn ghost"
                onClick={() => fileRef.current?.click()}
              >
                Import spec file…
              </button>
              <button type="button" className="btn" onClick={dismissOnboard}>
                Start verifying
              </button>
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}
