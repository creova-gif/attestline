import type {
  AgentBenchHistoryResponse,
  AgentBenchReport,
  AgentBenchTaskInfo,
  AgentLeaderboardResponse,
  AgentRunResult,
  AgentTranscript,
  AgentWorkflowName,
  ArtifactKind,
  ArtifactListResponse,
  ArtifactView,
  BenchmarkOptInResult,
  BenchmarkReport,
  CommsEventsResponse,
  CommsOptInResult,
  DecisionLogResponse,
  DecisionSupersedeResponse,
  RiskPrediction,
  PlaybookReport,
  SchedulePlan,
  AuditLogResponse,
  AuditRunsResponse,
  BillingCheckoutResponse,
  BillingPlansResponse,
  BillingPortalResponse,
  BillingSubscriptionResponse,
  BillingSummary,
  DriftReport,
  EdgeCaseChecklist,
  ExecutionGraph,
  FederateResponse,
  FixPrdResult,
  GithubAppCredentials,
  GithubInstallationToken,
  FlagAuditReport,
  OrgCreateResponse,
  OrgDashboardSummary,
  OrgKeyIssueResponse,
  OrgListResponse,
  OrgView,
  OnboardingStatus,
  PMDriftSummary,
  PublishProvider,
  PublishProvidersStatus,
  McpToolsResponse,
  PluginInspection,
  ProgressReport,
  PublishResult,
  ReleaseNotesReport,
  RepoFileResponse,
  RepoMap,
  ScopeCoverageDetail,
  TelemetryAuditReport,
  TelemetryVerificationReport,
  TicketProvider,
  TicketSyncReport,
  WhoAmI,
  SSOSession,
  SSOStatus,
  EvidenceLinkKind,
} from "@/lib/types";

const ORG_KEY_STORAGE = "attestline_org_key";

/** Per-user org key (pmk_…) stored client-side and sent on every request.
 *  The proxy prefers a caller-supplied Authorization header over the
 *  deployment token, so an org-key holder sees their own identity — and in
 *  public deployments the key is the only credential the proxy will send. */
export function setOrgKey(key: string): void {
  localStorage.setItem(ORG_KEY_STORAGE, key.trim());
}

export function clearOrgKey(): void {
  localStorage.removeItem(ORG_KEY_STORAGE);
}

export function hasOrgKey(): boolean {
  return Boolean(localStorage.getItem(ORG_KEY_STORAGE)?.trim());
}

function authHeaders(): Record<string, string> {
  const key =
    typeof window === "undefined"
      ? ""
      : (localStorage.getItem(ORG_KEY_STORAGE)?.trim() ?? "");
  return key ? { Authorization: `Bearer ${key}` } : {};
}

export class ApiError extends Error {
  status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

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
  throw new ApiError(resp.status, `Attestline API ${resp.status}: ${detail}`);
}

async function postJson<T>(path: string, body: unknown): Promise<T> {
  const resp = await fetch(`/api/attestline/${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders() },
    body: JSON.stringify(body),
    cache: "no-store",
  });
  return (await (await checkResponse(resp)).json()) as T;
}

async function getJson<T>(path: string): Promise<T> {
  const resp = await fetch(`/api/attestline/${path}`, {
    cache: "no-store",
    headers: authHeaders(),
  });
  return (await (await checkResponse(resp)).json()) as T;
}

async function putJson<T>(path: string, body: unknown): Promise<T> {
  const resp = await fetch(`/api/attestline/${path}`, {
    method: "PUT",
    headers: { "Content-Type": "application/json", ...authHeaders() },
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

export function verifyProgress(args: {
  prd_markdown: string;
  repo_root: string;
  prd_path: string;
}): Promise<ProgressReport> {
  return postJson<ProgressReport>("verify/progress", args);
}

export function buildExecutionGraph(args: {
  prd_markdown: string;
  repo_root: string;
  prd_path: string;
}): Promise<ExecutionGraph> {
  return postJson<ExecutionGraph>("execution-graph", args);
}

export function indexRepo(repo_root: string): Promise<RepoMap> {
  return postJson<RepoMap>("index", { repo_root });
}

export function fixPrd(args: {
  prd_markdown: string;
  repo_root: string;
  prd_path: string;
  apply: boolean;
}): Promise<FixPrdResult> {
  return postJson<FixPrdResult>("fix-prd", args);
}

export function federateRepos(args: {
  repos: Record<string, string>;
  prd_markdown: string | null;
  prd_path: string;
}): Promise<FederateResponse> {
  return postJson<FederateResponse>("federate", args);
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

export function runTelemetryAudit(args: {
  prd_markdown: string;
  repo_root: string;
}): Promise<TelemetryAuditReport> {
  return postJson<TelemetryAuditReport>("telemetry/audit", args);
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

export function getPublishProviders(): Promise<PublishProvidersStatus> {
  return getJson<PublishProvidersStatus>("publish/providers");
}

export function getScopeCoverage(args: {
  prd_markdown: string;
  repo_root: string;
}): Promise<ScopeCoverageDetail> {
  return postJson<ScopeCoverageDetail>("scope-coverage", args);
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

export function getAuditRuns(limit = 100): Promise<AuditRunsResponse> {
  return getJson<AuditRunsResponse>(`audit-runs?limit=${limit}`);
}

export function getRepoFile(args: {
  repo_root: string;
  path: string;
}): Promise<RepoFileResponse> {
  const params = new URLSearchParams(args);
  return getJson<RepoFileResponse>(`repo/file?${params.toString()}`);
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

/** Self-serve signup — unauthenticated org creation. Returns the first
 *  admin API key exactly once; the caller stores it immediately. */
export function signupWorkspace(args: {
  name: string;
  org_id?: string;
}): Promise<OrgCreateResponse> {
  return postJson<OrgCreateResponse>("signup", args);
}

export function getOnboarding(): Promise<OnboardingStatus> {
  return getJson<OnboardingStatus>("onboarding");
}

export function issueOrgKey(args: {
  org_id: string;
  label?: string;
  role?: "admin" | "member";
}): Promise<OrgKeyIssueResponse> {
  return postJson<OrgKeyIssueResponse>(`orgs/${args.org_id}/keys`, {
    label: args.label ?? "",
    role: args.role ?? "member",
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

export function removeOrgRoot(args: {
  org_id: string;
  root: string;
}): Promise<OrgView> {
  return postJson<OrgView>(`orgs/${args.org_id}/roots/remove`, {
    root: args.root,
  });
}

export function setOrgGitHubOrgs(args: {
  org_id: string;
  github_orgs: string[];
}): Promise<OrgView> {
  return putJson<OrgView>(`orgs/${args.org_id}/github-orgs`, {
    github_orgs: args.github_orgs,
  });
}

export function getSSOStatus(): Promise<SSOStatus> {
  return getJson<SSOStatus>("auth/status");
}

export function getBillingPlans(): Promise<BillingPlansResponse> {
  return getJson<BillingPlansResponse>("billing/plans");
}

export function getBillingSummary(orgId?: string): Promise<BillingSummary> {
  const qs = orgId ? `?org_id=${encodeURIComponent(orgId)}` : "";
  return getJson<BillingSummary>(`billing/summary${qs}`);
}

export function createBillingCheckout(args: {
  plan_id: string;
  success_url: string;
  cancel_url: string;
  org_id?: string;
}): Promise<BillingCheckoutResponse> {
  return postJson<BillingCheckoutResponse>("billing/checkout", args);
}

export function createBillingPortal(args: {
  return_url: string;
  org_id?: string;
}): Promise<BillingPortalResponse> {
  return postJson<BillingPortalResponse>("billing/portal", args);
}

export function cancelBillingSubscription(args: {
  org_id?: string;
}): Promise<BillingSubscriptionResponse> {
  return postJson<BillingSubscriptionResponse>("billing/cancel", args);
}

export function resumeBillingSubscription(args: {
  org_id?: string;
}): Promise<BillingSubscriptionResponse> {
  return postJson<BillingSubscriptionResponse>("billing/resume", args);
}

export function selectSSOOrg(args: {
  pre_token: string;
  org_id: string;
}): Promise<SSOSession> {
  return postJson<SSOSession>("auth/github/select", args);
}

async function delJson<T>(path: string): Promise<T> {
  const resp = await fetch(`/api/attestline/${path}`, {
    method: "DELETE",
    headers: authHeaders(),
    cache: "no-store",
  });
  return (await (await checkResponse(resp)).json()) as T;
}

export function listArtifacts(args: {
  kind?: ArtifactKind;
  product?: string;
}): Promise<ArtifactListResponse> {
  const params = new URLSearchParams();
  if (args.kind) params.set("kind", args.kind);
  if (args.product) params.set("product", args.product);
  const qs = params.toString();
  return getJson<ArtifactListResponse>(`artifacts${qs ? `?${qs}` : ""}`);
}

export function createArtifact(args: {
  kind: ArtifactKind;
  title: string;
  body?: string;
  product?: string;
  attrs?: Record<string, unknown>;
}): Promise<ArtifactView> {
  return postJson<ArtifactView>("artifacts", args);
}

export function predictRisk(args: {
  prd_markdown: string;
  repo_root: string;
  prd_path: string;
}): Promise<RiskPrediction> {
  return postJson<RiskPrediction>("risk/predict", args);
}

export function planSchedule(args: {
  prd_markdown: string;
  repo_root: string;
  prd_path: string;
}): Promise<SchedulePlan> {
  return postJson<SchedulePlan>("schedule/plan", args);
}

export function getPlaybooks(): Promise<PlaybookReport> {
  return getJson<PlaybookReport>("playbooks");
}

export function getDecisions(args?: {
  product?: string;
}): Promise<DecisionLogResponse> {
  const params = new URLSearchParams();
  if (args?.product) params.set("product", args.product);
  const qs = params.toString();
  return getJson<DecisionLogResponse>(`artifacts/decisions${qs ? `?${qs}` : ""}`);
}

export function supersedeDecision(args: {
  artifact_id: string;
  superseded_by: string;
}): Promise<DecisionSupersedeResponse> {
  return postJson<DecisionSupersedeResponse>(
    "artifacts/decisions/supersede",
    args,
  );
}

export async function deleteArtifact(artifactId: string): Promise<void> {
  const resp = await fetch(
    `/api/attestline/artifacts/${encodeURIComponent(artifactId)}`,
    { method: "DELETE", headers: authHeaders(), cache: "no-store" },
  );
  await checkResponse(resp);
}

export function addArtifactLink(
  artifactId: string,
  args: {
    kind: EvidenceLinkKind;
    ref: string;
    note?: string;
    verify?: boolean;
    repo_root?: string;
  },
): Promise<ArtifactView> {
  return postJson<ArtifactView>(
    `artifacts/${encodeURIComponent(artifactId)}/links`,
    args,
  );
}

export function removeArtifactLink(
  artifactId: string,
  kind: EvidenceLinkKind,
  ref: string,
): Promise<ArtifactView> {
  return delJson(
    `artifacts/${encodeURIComponent(artifactId)}/links/${kind}/${encodeURIComponent(ref)}`,
  );
}

export function runAgentWorkflow(args: {
  workflow: AgentWorkflowName;
  prd_markdown: string;
  repo_root: string;
  prd_path: string;
  offline?: boolean;
}): Promise<AgentRunResult> {
  return postJson<AgentRunResult>("agent/run", args);
}

export function getGithubAppManifest(args: {
  name?: string;
  webhook_url: string;
  redirect_url?: string;
}): Promise<Record<string, unknown>> {
  const params = new URLSearchParams({ webhook_url: args.webhook_url });
  if (args.name) params.set("name", args.name);
  if (args.redirect_url) params.set("redirect_url", args.redirect_url);
  return getJson<Record<string, unknown>>(
    `github-app/manifest?${params.toString()}`,
  );
}

export function exchangeGithubManifestCode(
  code: string,
): Promise<GithubAppCredentials> {
  return postJson<GithubAppCredentials>("github-app/manifest/conversions", {
    code,
  });
}

export function getGithubInstallationToken(
  installationId: number,
): Promise<GithubInstallationToken> {
  return postJson<GithubInstallationToken>(
    `github-app/installations/${installationId}/token`,
    {},
  );
}

export function getPluginInspection(repoRoot: string): Promise<PluginInspection> {
  return getJson<PluginInspection>(
    `plugin/inspect?repo_root=${encodeURIComponent(repoRoot)}`,
  );
}

export function getMcpTools(): Promise<McpToolsResponse> {
  return getJson<McpToolsResponse>("mcp/tools");
}

export function clearServerCache(): Promise<{ status: string; cleared_entries: number }> {
  return postJson("cache/clear", {});
}

export function getBenchmarks(): Promise<BenchmarkReport> {
  return getJson<BenchmarkReport>("benchmarks");
}

export function setBenchmarkOptIn(
  optedIn: boolean,
): Promise<BenchmarkOptInResult> {
  return putJson<BenchmarkOptInResult>("benchmark/opt-in", {
    opted_in: optedIn,
  });
}

export interface AgentBenchRunInput {
  task_id: string;
  repo_root: string;
  prd_markdown?: string;
  prd_path?: string;
  ticket_id?: string;
  ticket_title?: string;
  ticket_description?: string;
  provider?: "linear" | "jira";
  diff_text?: string;
  telemetry_events?: Record<string, unknown>[];
}

export function getAgentBenchTasks(): Promise<AgentBenchTaskInfo[]> {
  return getJson<AgentBenchTaskInfo[]>("bench/agents/tasks");
}

export function runAgentBenchReference(
  input: AgentBenchRunInput,
): Promise<AgentTranscript> {
  return postJson<AgentTranscript>("bench/agents/reference", input);
}

export function scoreAgentBench(
  input: AgentBenchRunInput & { transcripts: AgentTranscript[] },
): Promise<AgentBenchReport> {
  return postJson<AgentBenchReport>("bench/agents/score", input);
}

export function getAgentBenchHistory(): Promise<AgentBenchHistoryResponse> {
  return getJson<AgentBenchHistoryResponse>("bench/agents/history");
}

export function getAgentLeaderboard(): Promise<AgentLeaderboardResponse> {
  return getJson<AgentLeaderboardResponse>("bench/agents/leaderboard");
}

export function getCommsEvents(
  orgId?: string,
  provider?: string,
): Promise<CommsEventsResponse> {
  const params = new URLSearchParams();
  if (orgId) params.set("org_id", orgId);
  if (provider) params.set("provider", provider);
  const qs = params.toString();
  return getJson<CommsEventsResponse>(`comms/events${qs ? `?${qs}` : ""}`);
}

export function setCommsOptIn(
  optedIn: boolean,
  orgId?: string,
): Promise<CommsOptInResult> {
  return putJson<CommsOptInResult>("comms/opt-in", {
    opted_in: optedIn,
    org_id: orgId ?? "",
  });
}
