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
import DecisionsView from "@/components/DecisionsView";
import AuditLogView from "@/components/AuditLogView";
import BillingView from "@/components/BillingView";
import DashboardView from "@/components/DashboardView";
import StatusView from "@/components/StatusView";
import SignInView from "@/components/SignInView";
import ContractsPane from "@/components/ContractsPane";
import FlagsView from "@/components/FlagsView";
import FederationView from "@/components/FederationView";
import OnboardingView from "@/components/OnboardingView";
import PrdImportView from "@/components/PrdImportView";
import OrganizationsView from "@/components/OrganizationsView";
import PublishView from "@/components/PublishView";
import PrCheckView from "@/components/PrCheckView";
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
import GitHubAppView from "@/components/GitHubAppView";
import DisconnectView from "@/components/DisconnectView";
import OrgSecurityView from "@/components/OrgSecurityView";
import MembersRolesView from "@/components/MembersRolesView";
import SystemStatesView from "@/components/SystemStatesView";
import RepoListView from "@/components/RepoListView";
import PrdEditorView from "@/components/PrdEditorView";
import TicketSyncView from "@/components/TicketSyncView";
import RequirementDetailView from "@/components/RequirementDetailView";
import WelcomeView from "@/components/WelcomeView";
import RepoIndexView from "@/components/RepoIndexView";
import GlobalSearchView from "@/components/GlobalSearchView";
import NotificationsView from "@/components/NotificationsView";
import RepoDashboardView from "@/components/RepoDashboardView";
import AdrExplorerView from "@/components/AdrExplorerView";
import PluginInstallView from "@/components/PluginInstallView";
import McpConfigView from "@/components/McpConfigView";
import PreferencesView from "@/components/PreferencesView";
import { applyLivePrefs, loadPrefs } from "@/lib/prefs";
import ContractExplorerView from "@/components/ContractExplorerView";
import ContractCompareView from "@/components/ContractCompareView";
import VerificationView from "@/components/VerificationView";
import ExecutionGraphView from "@/components/ExecutionGraphView";
import RiskPredictionView from "@/components/RiskPredictionView";
import ScheduleView from "@/components/ScheduleView";
import PlaybooksView from "@/components/PlaybooksView";
import BenchmarksView from "@/components/BenchmarksView";
import TicketsView from "@/components/TicketsView";

const DEFAULT_PRD = `# Order Service PRD

## Data Model
- \`Order\` in \`app/models.py\` with fields \`order_id: str\`, \`total_cents: int\`

## API Surface
- \`GET /orders/{order_id}\` returns an \`Order\`
`;

export type View =
  | "dashboard"
  | "status"
  | "agent"
  | "workspace"
  | "evidence"
  | "onboarding"
  | "prd-import"
  | "requirements"
  | "artifacts"
  | "decisions"
  | "readiness"
  | "gate-checklist"
  | "scope-coverage"
  | "notes"
  | "contracts"
  | "contract-compare"
  | "progress-verify"
  | "execution-graph"
  | "risk-predict"
  | "schedule"
  | "playbooks"
  | "benchmarks"
  | "flags"
  | "telemetry"
  | "history"
  | "repair"
  | "federation"
  | "tickets"
  | "summary"
  | "publish"
  | "pr-check"
  | "audit-log"
  | "security"
  | "integrations"
  | "github-app"
  | "disconnect"
  | "org-security"
  | "members-roles"
  | "system-states"
  | "repo-list"
  | "prd-editor"
  | "ticket-sync"
  | "req-detail"
  | "welcome"
  | "repo-index"
  | "global-search"
  | "notifications"
  | "repo-dashboard"
  | "adrs"
  | "plugins"
  | "mcp"
  | "preferences"
  | "api-access"
  | "billing"
  | "organizations"
  | "sign-in";

function TurnstileMark() {
  return (
    <svg width="20" height="20" viewBox="0 0 24 24" aria-hidden="true">
      <rect x="3" y="4" width="2.5" height="16" fill="var(--pmc-status-verified)" />
      <rect x="8" y="7" width="13" height="2.5" fill="var(--pmc-text-primary)" />
      <rect x="8" y="14.5" width="13" height="2.5" fill="var(--pmc-text-primary)" />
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
  const [view, setView] = useState<View>("status");
  const [auditedPrd, setAuditedPrd] = useState<string | null>(null);
  const [showOnboard, setShowOnboard] = useState(false);
  const [importNote, setImportNote] = useState<string | null>(null);
  // Public deployments (ATTESTLINE_UI_PUBLIC) send no deployment credential —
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
    const prefs = loadPrefs();
    applyLivePrefs(prefs);
    const valid = new Set<string>([
      "dashboard", "status", "agent", "notifications", "global-search", "welcome",
      "onboarding", "prd-import", "workspace", "requirements", "evidence",
      "artifacts", "contracts", "contract-compare", "flags", "telemetry",
      "history", "repair", "federation", "tickets", "summary", "readiness",
      "gate-checklist", "scope-coverage", "notes", "publish", "pr-check",
      "organizations", "billing", "org-security", "members-roles", "system-states", "repo-list", "prd-editor", "ticket-sync", "audit-log", "api-access",
      "security", "integrations", "github-app", "disconnect", "sign-in",
      "repo-dashboard", "repo-index", "adrs", "plugins", "mcp", "preferences",
    ]);
    if (valid.has(prefs.defaultView)) {
      setView(prefs.defaultView as View);
    }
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
        window.sessionStorage.getItem("attestline_sso_expect") === "1";
      window.sessionStorage.removeItem("attestline_sso_expect");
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
      if (pre) window.sessionStorage.setItem("attestline_sso_pre", pre);
      if (ssoError)
        window.sessionStorage.setItem("attestline_sso_error", ssoError);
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
      setLastAuditAt(Date.now());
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
  const [navOpen, setNavOpen] = useState(false);
  const railRef = useRef<HTMLElement>(null);
  const navTriggerRef = useRef<HTMLButtonElement>(null);

  function openNavigation(trigger: HTMLButtonElement) {
    navTriggerRef.current = trigger;
    setNavOpen(true);
  }

  function closeNavigation() {
    setNavOpen(false);
    navTriggerRef.current?.focus();
  }

  useEffect(() => {
    if (navOpen) railRef.current?.querySelector("button")?.focus();
  }, [navOpen]);
  const [paletteQuery, setPaletteQuery] = useState("");
  const [paletteIndex, setPaletteIndex] = useState(0);
  const [lastAuditAt, setLastAuditAt] = useState<number | null>(null);

  type PaletteItem = {
    group: "command" | "navigate" | "recent";
    icon: string;
    label: string;
    hint?: string;
    badge?: string;
    run: () => void;
  };

  const paletteCommands: PaletteItem[] = [
    {
      group: "command",
      icon: "▷",
      label: "Run drift audit",
      hint: "full repo sweep",
      badge: "↵",
      run: () => void runAudit(),
    },
    {
      group: "command",
      icon: "☐",
      label: "Generate checklist",
      hint: "edge cases",
      badge: "engine",
      run: () => void runChecklist(),
    },
    {
      group: "command",
      icon: "⇩",
      label: "Export release notes",
      hint: "markdown",
      badge: ".md",
      run: () => {
        setView("notes");
      },
    },
  ];

  const paletteNav: PaletteItem[] = [
    { group: "navigate", icon: "→", label: "Status", run: () => setView("status") },
    { group: "navigate", icon: "→", label: "Dashboard", run: () => setView("dashboard") },
    { group: "navigate", icon: "→", label: "PM agent", run: () => setView("agent") },
    { group: "navigate", icon: "→", label: "Notifications", run: () => setView("notifications") },
    { group: "navigate", icon: "→", label: "Global search", run: () => setView("global-search") },
    { group: "navigate", icon: "→", label: "Welcome", run: () => setView("welcome") },
    { group: "navigate", icon: "→", label: "Onboarding", run: () => setView("onboarding") },
    { group: "navigate", icon: "→", label: "Import PRD", run: () => setView("prd-import") },
    { group: "navigate", icon: "→", label: "Living PRD", run: () => goSpec("spec") },
    { group: "navigate", icon: "→", label: "Requirements", run: () => setView("requirements") },
    { group: "navigate", icon: "→", label: "Drift findings", badge: report ? `${report.findings.length}` : undefined, run: () => goSpec("findings") },
    { group: "navigate", icon: "→", label: "Evidence inspector", run: () => setView("evidence") },
    { group: "navigate", icon: "→", label: "Edge cases", run: () => goSpec("checklist") },
    { group: "navigate", icon: "→", label: "Artifacts", run: () => setView("artifacts") },
    { group: "navigate", icon: "→", label: "Plugins", run: () => setView("plugins") },
    { group: "navigate", icon: "→", label: "MCP server", run: () => setView("mcp") },
    { group: "navigate", icon: "→", label: "Preferences", run: () => setView("preferences") },
    { group: "navigate", icon: "→", label: "ADRs", run: () => setView("adrs") },
    { group: "navigate", icon: "→", label: "Repo dashboard", run: () => setView("repo-dashboard") },
    { group: "navigate", icon: "→", label: "Index status", run: () => setView("repo-index") },
    { group: "navigate", icon: "→", label: "Contract explorer", run: () => setView("contracts") },
    { group: "navigate", icon: "→", label: "Contract compare", run: () => setView("contract-compare") },
    { group: "navigate", icon: "✓", label: "Progress verification", run: () => setView("progress-verify") },
    { group: "navigate", icon: "◈", label: "Execution graph", run: () => setView("execution-graph") },
    { group: "navigate", icon: "◆", label: "Decision memory", run: () => setView("decisions") },
    { group: "navigate", icon: "▲", label: "Risk prediction", run: () => setView("risk-predict") },
    { group: "navigate", icon: "≡", label: "Schedule & critical path", run: () => setView("schedule") },
    { group: "navigate", icon: "▶", label: "Execution playbooks", run: () => setView("playbooks") },
    { group: "navigate", icon: "▦", label: "Benchmarks", run: () => setView("benchmarks") },
    { group: "navigate", icon: "→", label: "Flag verification", run: () => setView("flags") },
    { group: "navigate", icon: "→", label: "Telemetry verification", run: () => setView("telemetry") },
    { group: "navigate", icon: "→", label: "Verification history", run: () => setView("history") },
    { group: "navigate", icon: "→", label: "Citation repair", run: () => setView("repair") },
    { group: "navigate", icon: "→", label: "Federation", run: () => setView("federation") },
    { group: "navigate", icon: "→", label: "Ticket audit", run: () => setView("tickets") },
    { group: "navigate", icon: "→", label: "PM summary", run: () => setView("summary") },
    { group: "navigate", icon: "→", label: "Readiness", run: () => setView("readiness") },
    { group: "navigate", icon: "→", label: "Gate checklist", run: () => setView("gate-checklist") },
    { group: "navigate", icon: "→", label: "Scope coverage", run: () => setView("scope-coverage") },
    { group: "navigate", icon: "→", label: "Release notes", run: () => setView("notes") },
    { group: "navigate", icon: "→", label: "Publish", run: () => setView("publish") },
    { group: "navigate", icon: "→", label: "PR check", run: () => setView("pr-check") },
    { group: "navigate", icon: "→", label: "Organizations", run: () => setView("organizations") },
    { group: "navigate", icon: "→", label: "Billing", run: () => setView("billing") },
    { group: "navigate", icon: "→", label: "Organization", run: () => setView("org-security") },
    { group: "navigate", icon: "→", label: "Members & roles", run: () => setView("members-roles") },
    { group: "navigate", icon: "→", label: "System states", run: () => setView("system-states") },
    { group: "navigate", icon: "→", label: "Repositories", run: () => setView("repo-list") },
    { group: "navigate", icon: "→", label: "PRD editor", run: () => setView("prd-editor") },
    { group: "navigate", icon: "→", label: "Linear / Jira", run: () => setView("ticket-sync") },
    { group: "navigate", icon: "→", label: "Requirement detail", run: () => setView("req-detail") },
    { group: "navigate", icon: "→", label: "Audit log", run: () => setView("audit-log") },
    { group: "navigate", icon: "→", label: "API access", run: () => setView("api-access") },
    { group: "navigate", icon: "→", label: "Security", run: () => setView("security") },
    { group: "navigate", icon: "→", label: "Integrations", run: () => setView("integrations") },
    { group: "navigate", icon: "→", label: "GitHub App", run: () => setView("github-app") },
    { group: "navigate", icon: "→", label: "Disconnect repo", run: () => setView("disconnect") },
    { group: "navigate", icon: "→", label: "Sign in", run: () => setView("sign-in") },
  ];

  const severityRank: Record<string, number> = {
    blocking: 0,
    critical: 0,
    drift: 1,
    warning: 1,
    info: 2,
    low: 2,
  };

  const paletteRecent: PaletteItem[] = report
    ? [
        {
          group: "recent",
          icon: "◷",
          label: `audit · ${report.status.toLowerCase()}`,
          hint: lastAuditAt
            ? new Date(lastAuditAt).toLocaleTimeString([], {
                hour: "2-digit",
                minute: "2-digit",
              })
            : undefined,
          badge: `${report.alignment_score.overall_score}/100`,
          run: () => goSpec("findings"),
        },
        ...[...report.findings]
          .sort(
            (a, b) =>
              (severityRank[a.severity] ?? 3) - (severityRank[b.severity] ?? 3),
          )
          .slice(0, 2)
          .map((finding) => ({
            group: "recent" as const,
            icon: "◷",
            label: finding.spec_reference,
            hint: finding.message,
            badge: finding.severity,
            run: () => setView("evidence"),
          })),
      ]
    : [];

  const paletteAll = [...paletteCommands, ...paletteNav, ...paletteRecent];

  const paletteResults = paletteAll.filter((item) =>
    `${item.label} ${item.hint ?? ""}`
      .toLowerCase()
      .includes(paletteQuery.trim().toLowerCase()),
  );

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setPaletteOpen((open) => {
          if (!open) {
            setPaletteQuery("");
            setPaletteIndex(0);
          }
          return !open;
        });
      } else if (event.key === "Escape") {
        setPaletteOpen(false);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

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

      <nav
        ref={railRef}
        id="workspace-navigation"
        className={`rail${navOpen ? " open" : ""}`}
        aria-label="Workspace navigation"
        onClick={() => { if (navOpen) closeNavigation(); }}
        onKeyDown={(event) => {
          if (!navOpen) return;
          if (event.key === "Escape") {
            event.preventDefault();
            closeNavigation();
          }
        }}
        onBlur={(event) => {
          if (navOpen && !event.currentTarget.contains(event.relatedTarget)) {
            setNavOpen(false);
          }
        }}
      >
        <div className="brand">
          <TurnstileMark />
          <span className="brand-txt">
            attestline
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
        <button
          type="button"
          className={`nav-item${view === "playbooks" ? " active" : ""}`}
          onClick={() => setView("playbooks")}
        >
          Playbooks
        </button>

        <div className="nav-sec">Workspace</div>
        <button
          type="button"
          className={`nav-item${view === "status" ? " active" : ""}`}
          onClick={() => setView("status")}
        >
          Status
          {report && report.findings.length > 0 ? (
            <span className="count">{report.findings.length}</span>
          ) : null}
        </button>
        <button
          type="button"
          className={`nav-item${view === "dashboard" ? " active" : ""}`}
          onClick={() => setView("dashboard")}
        >
          Dashboard
        </button>
        <button
          type="button"
          className={`nav-item${view === "notifications" ? " active" : ""}`}
          onClick={() => setView("notifications")}
        >
          Notifications
        </button>
        <button
          type="button"
          className={`nav-item${view === "global-search" ? " active" : ""}`}
          onClick={() => setView("global-search")}
        >
          Search
        </button>
        <button
          type="button"
          className={`nav-item${view === "welcome" ? " active" : ""}`}
          onClick={() => setView("welcome")}
        >
          Welcome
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
          className={`nav-item${view === "prd-import" ? " active" : ""}`}
          onClick={() => setView("prd-import")}
        >
          Import PRD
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
          className={`nav-item${view === "prd-editor" ? " active" : ""}`}
          onClick={() => setView("prd-editor")}
        >
          PRD editor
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
          className={`nav-item${view === "req-detail" ? " active" : ""}`}
          onClick={() => setView("req-detail")}
        >
          Requirement detail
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
          className={`nav-item${view === "adrs" ? " active" : ""}`}
          onClick={() => setView("adrs")}
        >
          ADRs
          {repoMap && repoMap.adrs.length > 0 ? (
            <span className="count">{repoMap.adrs.length}</span>
          ) : null}
        </button>
        <button
          type="button"
          className={`nav-item${view === "artifacts" ? " active" : ""}`}
          onClick={() => setView("artifacts")}
        >
          Artifacts
        </button>
        <button
          type="button"
          className={`nav-item${view === "decisions" ? " active" : ""}`}
          onClick={() => setView("decisions")}
        >
          Decisions
        </button>
        <button
          type="button"
          className={`nav-item${view === "risk-predict" ? " active" : ""}`}
          onClick={() => setView("risk-predict")}
        >
          Risk prediction
        </button>
        <button
          type="button"
          className={`nav-item${view === "schedule" ? " active" : ""}`}
          onClick={() => setView("schedule")}
        >
          Schedule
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
          className={`nav-item${view === "contract-compare" ? " active" : ""}`}
          onClick={() => setView("contract-compare")}
        >
          Contract compare
        </button>
        <button
          type="button"
          className={`nav-item${view === "progress-verify" ? " active" : ""}`}
          onClick={() => setView("progress-verify")}
        >
          Progress verification
        </button>
        <button
          type="button"
          className={`nav-item${view === "execution-graph" ? " active" : ""}`}
          onClick={() => setView("execution-graph")}
        >
          Execution graph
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
        <button
          type="button"
          className={`nav-item${view === "pr-check" ? " active" : ""}`}
          onClick={() => setView("pr-check")}
        >
          PR check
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
          className={`nav-item${view === "org-security" ? " active" : ""}`}
          onClick={() => setView("org-security")}
        >
          Organization
        </button>
        <button
          type="button"
          className={`nav-item${view === "members-roles" ? " active" : ""}`}
          onClick={() => setView("members-roles")}
        >
          Members &amp; roles
        </button>
        <button
          type="button"
          className={`nav-item${view === "system-states" ? " active" : ""}`}
          onClick={() => setView("system-states")}
        >
          System states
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
          className={`nav-item${view === "benchmarks" ? " active" : ""}`}
          onClick={() => setView("benchmarks")}
        >
          Benchmarks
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
          className={`nav-item${view === "ticket-sync" ? " active" : ""}`}
          onClick={() => setView("ticket-sync")}
        >
          Linear / Jira
        </button>
        <button
          type="button"
          className={`nav-item${view === "github-app" ? " active" : ""}`}
          onClick={() => setView("github-app")}
        >
          GitHub App
        </button>
        <button
          type="button"
          className={`nav-item${view === "disconnect" ? " active" : ""}`}
          onClick={() => setView("disconnect")}
        >
          Disconnect
        </button>
        <button
          type="button"
          className={`nav-item${view === "sign-in" ? " active" : ""}`}
          onClick={() => setView("sign-in")}
        >
          Sign in
        </button>

        <div className="nav-sec">Setup</div>
        <button
          type="button"
          className={`nav-item${view === "plugins" ? " active" : ""}`}
          onClick={() => setView("plugins")}
        >
          Plugins
        </button>
        <button
          type="button"
          className={`nav-item${view === "mcp" ? " active" : ""}`}
          onClick={() => setView("mcp")}
        >
          MCP server
        </button>
        <button
          type="button"
          className={`nav-item${view === "preferences" ? " active" : ""}`}
          onClick={() => setView("preferences")}
        >
          Preferences
        </button>

        <div className="nav-sec">Repositories</div>
        <button
          type="button"
          className={`nav-item${view === "repo-dashboard" ? " active" : ""}`}
          onClick={() => setView("repo-dashboard")}
        >
          Dashboard
        </button>
        <button
          type="button"
          className={`nav-item${view === "repo-index" ? " active" : ""}`}
          onClick={() => setView("repo-index")}
        >
          Index status
        </button>
        <button
          type="button"
          className={`nav-item${view === "repo-list" ? " active" : ""}`}
          onClick={() => setView("repo-list")}
        >
          All repositories
        </button>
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

        <div className="rail-footer">attestline · ui 0.3.0 · api v1</div>
      </nav>
      {navOpen ? (
        <div
          className="rail-scrim"
          aria-hidden="true"
          onMouseDown={(event) => event.preventDefault()}
          onClick={closeNavigation}
        />
      ) : null}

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
            <div className="cmdk-input-row">
              <span className="cmdk-prompt" aria-hidden="true">
                &gt;
              </span>
              <input
                className="cmdk-input"
                type="text"
                placeholder="run audit, go to…"
                value={paletteQuery}
                onChange={(event) => {
                  setPaletteQuery(event.target.value);
                  setPaletteIndex(0);
                }}
                onKeyDown={(event) => {
                  if (event.key === "Enter") {
                    const item = paletteResults[paletteIndex] ?? paletteResults[0];
                    if (item) {
                      item.run();
                      setPaletteOpen(false);
                      setPaletteQuery("");
                      setPaletteIndex(0);
                    }
                  } else if (event.key === "ArrowDown") {
                    event.preventDefault();
                    setPaletteIndex((i) =>
                      paletteResults.length === 0
                        ? 0
                        : (i + 1) % paletteResults.length,
                    );
                  } else if (event.key === "ArrowUp") {
                    event.preventDefault();
                    setPaletteIndex((i) =>
                      paletteResults.length === 0
                        ? 0
                        : (i - 1 + paletteResults.length) % paletteResults.length,
                    );
                  }
                }}
                autoFocus
              />
              <span className="cmdk-kbd">⌘K</span>
            </div>
            <div className="cmdk-list" role="listbox">
              {paletteResults.length === 0 ? (
                <p className="empty-note">No matching commands.</p>
              ) : (
                (["command", "navigate", "recent"] as const).map((group) => {
                  const items = paletteResults.filter(
                    (item) => item.group === group,
                  );
                  if (items.length === 0) return null;
                  const header =
                    group === "command"
                      ? "Commands"
                      : group === "navigate"
                        ? "Navigate"
                        : "Recent";
                  return (
                    <div key={group} className="cmdk-group">
                      <div className="cmdk-group-head mono">{header}</div>
                      {items.map((item) => {
                        const flatIndex = paletteResults.indexOf(item);
                        return (
                          <button
                            key={`${item.group}-${item.label}`}
                            type="button"
                            role="option"
                            aria-selected={flatIndex === paletteIndex}
                            className={`cmdk-item${flatIndex === paletteIndex ? " sel" : ""}`}
                            onMouseEnter={() => setPaletteIndex(flatIndex)}
                            onClick={() => {
                              item.run();
                              setPaletteOpen(false);
                              setPaletteQuery("");
                              setPaletteIndex(0);
                            }}
                          >
                            <span className="cmdk-icon" aria-hidden="true">
                              {item.icon}
                            </span>
                            <span className="cmdk-label">{item.label}</span>
                            {item.hint ? (
                              <span className="cmdk-hint">— {item.hint}</span>
                            ) : null}
                            <span className="cmdk-spacer" />
                            {item.badge ? (
                              <span className="cmdk-badge mono">
                                {item.badge}
                              </span>
                            ) : null}
                          </button>
                        );
                      })}
                    </div>
                  );
                })
              )}
            </div>
            <div className="cmdk-foot">
              <span className="cmdk-hints">
                <span>
                  <kbd>↵</kbd> select
                </span>
                <span>
                  <kbd>↑↓</kbd> navigate
                </span>
                <span>
                  <kbd>esc</kbd> close
                </span>
              </span>
              <span className="cmdk-count mono">
                {paletteResults.length} result
                {paletteResults.length === 1 ? "" : "s"} · attestline
              </span>
            </div>
          </div>
        </div>
      ) : null}

      <div className="main">
        <header className="topbar">
          <button
            type="button"
            className="btn ghost mob-menu"
            aria-label="Open navigation"
            aria-controls="workspace-navigation"
            aria-expanded={navOpen}
            onClick={(event) => openNavigation(event.currentTarget)}
          >
            <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true">
              <path
                d="M2 4h12M2 8h12M2 12h12"
                fill="none"
                stroke="currentColor"
                strokeWidth="1.5"
                strokeLinecap="round"
              />
            </svg>
          </button>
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
          <div style={{ display: view === "plugins" ? "contents" : "none" }}>
            <PluginInstallView repoRoot={repoRoot} />
          </div>
          <div style={{ display: view === "mcp" ? "contents" : "none" }}>
            <McpConfigView />
          </div>
          <div style={{ display: view === "preferences" ? "contents" : "none" }}>
            <PreferencesView repoMap={repoMap} onNavigate={setView} />
          </div>
          <div style={{ display: view === "adrs" ? "contents" : "none" }}>
            <AdrExplorerView
              repoRoot={repoRoot}
              repoMap={repoMap}
              prdMarkdown={prdMarkdown}
            />
          </div>
          <div
            style={{ display: view === "repo-dashboard" ? "contents" : "none" }}
          >
            <RepoDashboardView
              active={view === "repo-dashboard"}
              repoRoot={repoRoot}
              prdPath={prdPath}
              prdMarkdown={prdMarkdown}
              repoMap={repoMap}
              report={report}
              onNavigate={setView}
              onRepoMap={setRepoMap}
            />
          </div>
          <div
            style={{ display: view === "notifications" ? "contents" : "none" }}
          >
            <NotificationsView
              active={view === "notifications"}
              repoMap={repoMap}
              report={report}
              onNavigate={setView}
              onOpenIntegrations={() => setView("integrations")}
            />
          </div>
          <div
            style={{ display: view === "global-search" ? "contents" : "none" }}
          >
            <GlobalSearchView
              active={view === "global-search"}
              repoRoot={repoRoot}
              repoMap={repoMap}
              prdMarkdown={prdMarkdown}
              report={report}
              onNavigate={setView}
            />
          </div>
          <div
            style={{ display: view === "repo-index" ? "contents" : "none" }}
          >
            <RepoIndexView
              active={view === "repo-index"}
              repoRoot={repoRoot}
              repoMap={repoMap}
              onRepoMap={setRepoMap}
            />
          </div>
          <div
            style={{ display: view === "repo-list" ? "contents" : "none" }}
          >
            <RepoListView
              active={view === "repo-list"}
              repoRoot={repoRoot}
              repoMap={repoMap}
              onSelectRepo={(root) => {
                setRepoRoot(root);
                setView("repo-dashboard");
              }}
            />
          </div>
          <div
            style={{ display: view === "welcome" ? "contents" : "none" }}
          >
            <WelcomeView
              active={view === "welcome"}
              onOpenApiAccess={() => setView("api-access")}
              onOpenPrdImport={() => setView("prd-import")}
              onOpenOnboarding={() => setView("onboarding")}
            />
          </div>
          <div
            style={{ display: view === "onboarding" ? "contents" : "none" }}
          >
            <OnboardingView active={view === "onboarding"} />
          </div>
          <div
            style={{ display: view === "prd-import" ? "contents" : "none" }}
          >
            <PrdImportView
              repoRoot={repoRoot}
              prdPath={prdPath}
              active={view === "prd-import"}
              onOpenArtifacts={() => setView("artifacts")}
            />
          </div>
          <div
            style={{ display: view === "status" ? "contents" : "none" }}
          >
            <StatusView
              active={view === "status"}
              report={dirty ? null : report}
              auditBusy={busy === "audit"}
              onRunAudit={() => void runAudit()}
              onOpenFindings={() => goSpec("findings")}
              onOpenArtifacts={() => setView("artifacts")}
              prdPath={prdPath}
            />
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
              onOpenHistory={() => setView("history")}
              onOpenPrCheck={() => setView("pr-check")}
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
            style={{ display: view === "ticket-sync" ? "contents" : "none" }}
          >
            <TicketSyncView
              active={view === "ticket-sync"}
              repoRoot={repoRoot}
            />
          </div>
          <div
            style={{ display: view === "prd-editor" ? "contents" : "none" }}
          >
            <PrdEditorView
              active={view === "prd-editor"}
              prdMarkdown={prdMarkdown}
              onPrdChange={setPrdMarkdown}
              auditedPrd={auditedPrd}
              repoRoot={repoRoot}
              prdPath={prdPath}
              repoMap={repoMap}
              report={dirty ? null : report}
              checklist={checklist}
              dirty={dirty}
              busy={busy}
              onRunAudit={() => void runAudit()}
              onRunChecklist={() => void runChecklist()}
            />
          </div>
          <div
            style={{ display: view === "req-detail" ? "contents" : "none" }}
          >
            <RequirementDetailView
              active={view === "req-detail"}
              prdMarkdown={prdMarkdown}
              prdPath={prdPath}
              report={dirty ? null : report}
              repoMap={repoMap}
              busy={busy}
              onRunAudit={() => void runAudit()}
              onNavigate={setView}
            />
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
          <div
            style={{
              display: view === "contract-compare" ? "contents" : "none",
            }}
          >
            <ContractCompareView
              prdMarkdown={prdMarkdown}
              prdPath={prdPath}
              repoRoot={repoRoot}
              active={view === "contract-compare"}
            />
          </div>
          <div
            style={{
              display: view === "progress-verify" ? "contents" : "none",
            }}
          >
            <VerificationView
              repoRoot={repoRoot}
              prdPath={prdPath}
              prdMarkdown={prdMarkdown}
            />
          </div>
          <div
            style={{
              display: view === "execution-graph" ? "contents" : "none",
            }}
          >
            <ExecutionGraphView
              repoRoot={repoRoot}
              prdPath={prdPath}
              prdMarkdown={prdMarkdown}
            />
          </div>
          <div
            style={{
              display: view === "decisions" ? "contents" : "none",
            }}
          >
            <DecisionsView onOpenArtifacts={() => setView("artifacts")} />
          </div>
          <div
            style={{
              display: view === "risk-predict" ? "contents" : "none",
            }}
          >
            <RiskPredictionView
              repoRoot={repoRoot}
              prdPath={prdPath}
              prdMarkdown={prdMarkdown}
            />
          </div>
          <div
            style={{
              display: view === "schedule" ? "contents" : "none",
            }}
          >
            <ScheduleView
              repoRoot={repoRoot}
              prdPath={prdPath}
              prdMarkdown={prdMarkdown}
            />
          </div>
          <div
            style={{
              display: view === "playbooks" ? "contents" : "none",
            }}
          >
            <PlaybooksView
              repoRoot={repoRoot}
              prdPath={prdPath}
              prdMarkdown={prdMarkdown}
            />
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
          <div style={{ display: view === "pr-check" ? "contents" : "none" }}>
            <PrCheckView
              report={dirty ? null : report}
              repoRoot={repoRoot}
              prdPath={prdPath}
            />
          </div>
          <div style={{ display: view === "audit-log" ? "contents" : "none" }}>
            <AuditLogView />
          </div>
          <div style={{ display: view === "benchmarks" ? "contents" : "none" }}>
            <BenchmarksView repoRoot={repoRoot} prdMarkdown={prdMarkdown} />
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
            style={{ display: view === "github-app" ? "contents" : "none" }}
          >
            <GitHubAppView active={view === "github-app"} />
          </div>
          <div
            style={{ display: view === "disconnect" ? "contents" : "none" }}
          >
            <DisconnectView
              active={view === "disconnect"}
              prdMarkdown={prdMarkdown}
              repoMap={repoMap}
            />
          </div>
          <div
            style={{ display: view === "org-security" ? "contents" : "none" }}
          >
            <OrgSecurityView
              active={view === "org-security"}
              prdMarkdown={prdMarkdown}
              onOpenAuditLog={() => setView("audit-log")}
              onOpenSecurity={() => setView("security")}
              onOpenDisconnect={() => setView("disconnect")}
              onOpenApiAccess={() => setView("api-access")}
            />
          </div>
          <div
            style={{ display: view === "members-roles" ? "contents" : "none" }}
          >
            <MembersRolesView
              active={view === "members-roles"}
              onOpenApiAccess={() => setView("api-access")}
              onOpenOrg={() => setView("org-security")}
              onOpenBilling={() => setView("billing")}
            />
          </div>
          <div
            style={{ display: view === "system-states" ? "contents" : "none" }}
          >
            <SystemStatesView
              active={view === "system-states"}
              report={report}
              dirty={dirty}
              error={error}
              busy={busy}
              who={who}
              onRunAudit={() => void runAudit()}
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
        <nav className="mob-tabs" aria-label="Mobile sections">
          <button
            type="button"
            className={view === "workspace" && specTab === "findings" ? "on" : ""}
            onClick={() => goSpec("findings")}
          >
            Findings
            {findingCount > 0 ? <span className="mob-tab-count">{findingCount}</span> : null}
          </button>
          <button
            type="button"
            className={view === "dashboard" ? "on" : ""}
            onClick={() => setView("dashboard")}
          >
            Audit
          </button>
          <button
            type="button"
            className={view === "prd-editor" ? "on" : ""}
            onClick={() => setView("prd-editor")}
          >
            PRD
          </button>
          <button
            type="button"
            aria-controls="workspace-navigation"
            aria-expanded={navOpen}
            onClick={(event) => openNavigation(event.currentTarget)}
          >
            More
          </button>
        </nav>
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
              Attestline audits a spec against the contracts it finds in a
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
