import type {
  AuditLogResponse,
  DriftReport,
  EdgeCaseChecklist,
  FlagAuditReport,
  OrgCreateResponse,
  OrgDashboardSummary,
  OrgKeyIssueResponse,
  OrgListResponse,
  OrgView,
  PMDriftSummary,
  PublishProvider,
  PublishResult,
  ReleaseNotesReport,
  RepoMap,
  TelemetryVerificationReport,
  TicketProvider,
  TicketSyncReport,
  WhoAmI,
} from "@/lib/types";

async function checkResponse(resp: Response): Promise<Response> {
  if (resp.ok) return resp;
  const text = await resp.text();
  let detail = text.slice(0, 300);
  try {
    const parsed = JSON.parse(text) as { detail?: string };
    if (parsed.detail) detail = parsed.detail;
  } catch {
    // keep raw text
  }
  throw new Error(`PMCursor API ${resp.status}: ${detail}`);
}

async function postJson<T>(path: string, body: unknown): Promise<T> {
  const resp = await fetch(`/api/pmcursor/${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    cache: "no-store",
  });
  return (await (await checkResponse(resp)).json()) as T;
}

async function getJson<T>(path: string): Promise<T> {
  const resp = await fetch(`/api/pmcursor/${path}`, { cache: "no-store" });
  return (await (await checkResponse(resp)).json()) as T;
}

async function putJson<T>(path: string, body: unknown): Promise<T> {
  const resp = await fetch(`/api/pmcursor/${path}`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    cache: "no-store",
  });
  return (await (await checkResponse(resp)).json()) as T;
}

export function runDriftAudit(args: {
  prd_markdown: string;
  repo_root: string;
  prd_path: string;
}): Promise<DriftReport> {
  return postJson<DriftReport>("drift/audit", args);
}

export function indexRepo(repo_root: string): Promise<RepoMap> {
  return postJson<RepoMap>("index", { repo_root });
}

export function generateChecklist(args: {
  prd_markdown: string;
  repo_root: string;
}): Promise<EdgeCaseChecklist> {
  return postJson<EdgeCaseChecklist>("checklist", args);
}

export function getDashboard(args: {
  repo_root: string;
  prd_path: string;
}): Promise<OrgDashboardSummary> {
  const params = new URLSearchParams(args);
  return getJson<OrgDashboardSummary>(`dashboard?${params.toString()}`);
}

export function runReleaseNotes(args: {
  prd_markdown: string;
  diff_text: string;
  repo_root: string;
  prd_path: string;
  version: string;
}): Promise<ReleaseNotesReport> {
  return postJson<ReleaseNotesReport>("release-notes", args);
}

export function runFlagAudit(args: {
  prd_markdown: string;
  repo_root: string;
}): Promise<FlagAuditReport> {
  return postJson<FlagAuditReport>("flags/audit", args);
}

export function verifyTelemetry(args: {
  repo_root: string;
  events: Record<string, unknown>[];
}): Promise<TelemetryVerificationReport> {
  return postJson<TelemetryVerificationReport>("telemetry/verify", args);
}

export function summarizeDrift(args: {
  prd_markdown: string;
  repo_root: string;
  prd_path: string;
  offline: boolean;
}): Promise<PMDriftSummary> {
  return postJson<PMDriftSummary>("summarize", args);
}

export function auditTicket(args: {
  ticket_id: string;
  title: string;
  description: string;
  provider: TicketProvider;
  repo_root: string;
}): Promise<TicketSyncReport> {
  return postJson<TicketSyncReport>("tickets/audit", args);
}

export function publishRelease(args: {
  provider: PublishProvider;
  target: string;
  body: string;
  jira_base_url?: string;
  dry_run: boolean;
}): Promise<PublishResult> {
  return postJson<PublishResult>("publish", args);
}

export function getAuditLog(args: {
  event?: string;
  org_id?: string;
  since?: string;
  limit?: number;
}): Promise<AuditLogResponse> {
  const params = new URLSearchParams();
  if (args.event) params.set("event", args.event);
  if (args.org_id) params.set("org_id", args.org_id);
  if (args.since) params.set("since", args.since);
  if (args.limit) params.set("limit", String(args.limit));
  return getJson<AuditLogResponse>(`audit-log?${params.toString()}`);
}

export function getWhoAmI(): Promise<WhoAmI> {
  return getJson<WhoAmI>("whoami");
}

export function listOrgs(): Promise<OrgListResponse> {
  return getJson<OrgListResponse>("orgs");
}

export function getOrgMe(): Promise<OrgView> {
  return getJson<OrgView>("orgs/me");
}

export function createOrg(args: {
  name: string;
  org_id?: string;
}): Promise<OrgCreateResponse> {
  return postJson<OrgCreateResponse>("orgs", args);
}

export function issueOrgKey(args: {
  org_id: string;
  label?: string;
}): Promise<OrgKeyIssueResponse> {
  return postJson<OrgKeyIssueResponse>(`orgs/${args.org_id}/keys`, {
    label: args.label ?? "",
  });
}

export function revokeOrgKey(args: {
  org_id: string;
  key_id: string;
}): Promise<{ revoked: boolean; key_id: string }> {
  return postJson(`orgs/${args.org_id}/keys/${args.key_id}/revoke`, {});
}

export function setOrgRoots(args: {
  org_id: string;
  workspace_roots: string[];
}): Promise<OrgView> {
  return putJson<OrgView>(`orgs/${args.org_id}/roots`, {
    workspace_roots: args.workspace_roots,
  });
}
