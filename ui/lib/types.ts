// TypeScript mirrors of the Pydantic response models in src/attestline/models.py,
// checklists.py, and api/server.py. Field names match the JSON wire format.

export type CompletionStatus =
  | "DONE"
  | "DONE_WITH_CONCERNS"
  | "BLOCKED"
  | "NEEDS_CONTEXT";

export type SeverityLevel = "critical" | "high" | "medium" | "low";

export type DriftCategory =
  | "fabricated_citation"
  | "missing_model"
  | "missing_field"
  | "type_mismatch"
  | "missing_route"
  | "method_mismatch"
  | "unindexed_adr"
  | "missing_telemetry"
  | "telemetry_property_mismatch";

export type TelemetrySourceKind =
  | "track_event"
  | "langfuse"
  | "bigquery"
  | "posthog"
  | "vercel_analytics";

export type EdgeCasePriority = "P0" | "P1" | "P2";

export type EdgeCaseCategory =
  | "schema_validation"
  | "api_auth_error"
  | "telemetry"
  | "spec_drift";

export interface FieldContract {
  name: string;
  type_annotation: string;
  required: boolean;
  line: number;
}

export interface ModelContract {
  name: string;
  file_path: string;
  line: number;
  base_classes: string[];
  fields: FieldContract[];
}

export interface RouteContract {
  method: string;
  path: string;
  function_name: string;
  file_path: string;
  line: number;
  request_model: string | null;
  response_model: string | null;
}

export interface TelemetryContract {
  event_name: string;
  source_kind: TelemetrySourceKind;
  properties: string[];
  file_path: string;
  line: number;
}

export interface ADRContract {
  adr_id: string;
  title: string;
  status: string;
  file_path: string;
  line: number;
}

export interface RepoMap {
  repo_root: string;
  models: ModelContract[];
  routes: RouteContract[];
  telemetry: TelemetryContract[];
  adrs: ADRContract[];
  indexed_files: string[];
}

export interface FederateResponse {
  repo_map: RepoMap;
  drift_report: DriftReport | null;
}

export interface SpecAlignmentScore {
  overall_score: number;
  deterministic_score: number;
  workflow_score: number;
  has_acceptance_cards: boolean;
  has_rollback_section: boolean;
  has_out_of_scope_section: boolean;
  has_adr_references: boolean;
}

export interface DriftFinding {
  category: DriftCategory;
  severity: SeverityLevel;
  spec_reference: string;
  code_citation: string | null;
  message: string;
  remediation: string;
}

export interface DriftReport {
  prd_path: string;
  status: CompletionStatus;
  alignment_score: SpecAlignmentScore;
  total_spec_contracts: number;
  matched_contracts: number;
  total_citations_checked: number;
  fabricated_citations_count: number;
  findings: DriftFinding[];
}

export interface FixPrdResult {
  prd_path: string;
  updated_markdown: string;
  fixed_citations_count: number;
  fixed_types_count: number;
  applied: boolean;
}

export interface EdgeCaseItem {
  priority: EdgeCasePriority;
  category: EdgeCaseCategory;
  contract_name: string;
  citation: string;
  scenario: string;
  expected_behavior: string;
}

export interface EdgeCaseChecklist {
  repo_root: string;
  total_items: number;
  p0_count: number;
  items: EdgeCaseItem[];
  markdown: string;
}

export interface OrgDashboardSummary {
  repo_root: string;
  models_count: number;
  routes_count: number;
  telemetry_count: number;
  adrs_count: number;
  feature_flags_count: number;
  alignment_score: number;
  scope_coverage_percent: number;
  p0_checklist_items: number;
  status: CompletionStatus;
}

export interface ScopeCoverageReport {
  total_repo_contracts: number;
  covered_contracts: number;
  coverage_percent: number;
  uncovered_models: string[];
  uncovered_routes: string[];
  uncovered_telemetry: string[];
  uncovered_adrs: string[];
}

export interface ScopeCoverageItem {
  contract_kind: "model" | "route" | "telemetry" | "adr";
  name: string;
  citation: string;
  covered: boolean;
}

export interface ScopeCoverageDetail extends ScopeCoverageReport {
  items: ScopeCoverageItem[];
}

export interface ReleaseNotesEntry {
  contract_kind: "model" | "route" | "telemetry" | "adr";
  name: string;
  citation: string;
  covered_in_prd: boolean;
  summary: string;
}

export interface ReleaseNotesReport {
  version: string;
  prd_path: string;
  drift_status: CompletionStatus;
  alignment_score: number;
  changed_files_count: number;
  entries: ReleaseNotesEntry[];
  scope_coverage: ScopeCoverageReport;
  markdown: string;
}

export interface FlagAuditRow {
  flag_key: string;
  provider: "launchdarkly" | "statsig" | "unleash" | "generic";
  citation: string;
  declared_in_prd: boolean;
}

export interface FlagAuditReport {
  total_repo_flags: number;
  referenced_flags: string[];
  missing_prd_flags: string[];
  undocumented_repo_flags: string[];
  flags: FlagAuditRow[];
  rollback_ready: boolean;
  markdown: string;
}

export type TelemetryDriftStatus =
  | "matched"
  | "missing_in_samples"
  | "missing_properties"
  | "unindexed_event";

export interface TelemetryDriftItem {
  event_name: string;
  citation: string;
  status: TelemetryDriftStatus;
  missing_properties: string[];
  extra_properties: string[];
}

export interface TelemetryVerificationReport {
  total_code_events: number;
  total_observed_events: number;
  matched_events: number;
  items: TelemetryDriftItem[];
  markdown: string;
}

export type TelemetryAuditStatus =
  | "aligned"
  | "mismatch"
  | "missing"
  | "undocumented";

export interface TelemetryAuditRow {
  event_name: string;
  properties: string[];
  citation: string;
  source_kind: string | null;
  status: TelemetryAuditStatus;
  spec_declared: boolean;
  missing_properties: string[];
}

export interface TelemetryAuditReport {
  total_spec_events: number;
  total_code_events: number;
  aligned_events: number;
  mismatched_events: number;
  missing_events: number;
  undocumented_events: number;
  rows: TelemetryAuditRow[];
  markdown: string;
}

export type LLMMethod = "claude" | "deterministic";

export type ShipRecommendation = "ship" | "ship_with_notes" | "hold";

export interface PMDriftSummary {
  prd_path: string;
  method: LLMMethod;
  ship_recommendation: ShipRecommendation;
  headline: string;
  narrative_markdown: string;
  top_risks: string[];
  suggested_spec_edits: string[];
  drift_status: CompletionStatus;
}

export type TicketProvider = "linear" | "jira";

export interface TicketSyncReport {
  ticket_id: string;
  provider: TicketProvider;
  title: string;
  drift_report: DriftReport;
  comment_markdown: string;
}

export type PublishProvider = "github" | "linear" | "jira";

export interface PublishResult {
  provider: PublishProvider;
  target_id: string;
  dry_run: boolean;
  status_code: number;
  url: string;
  body_preview: string;
}

export interface PublishProvidersStatus {
  github: boolean;
  linear: boolean;
  jira: boolean;
}

export interface AuditEvent {
  event: string;
  timestamp: string;
  org_id: string;
  fields: Record<string, string>;
}

export interface AuditLogResponse {
  configured: boolean;
  events: AuditEvent[];
}

export type AuditRunStatus =
  | "DONE"
  | "DONE_WITH_CONCERNS"
  | "BLOCKED"
  | "NEEDS_CONTEXT";

export interface AuditRunRecord {
  timestamp: string;
  org_id: string;
  repo_root: string;
  prd_path: string;
  verifier: string;
  status: AuditRunStatus;
  score: number;
  matched_contracts: number;
  total_spec_contracts: number;
  citations_checked: number;
  fabricated_citations: number;
  findings_total: number;
  findings_critical: number;
}

export interface AuditRunsResponse {
  configured: boolean;
  runs: AuditRunRecord[];
}

export interface RepoFileResponse {
  path: string;
  repo_root: string;
  content: string;
}

export interface WhoAmI {
  authenticated: boolean;
  auth: "open" | "admin" | "org-key" | "sso";
  org_id: string | null;
  role: "admin" | "member" | null;
  subject?: string | null;
  expires_at?: number | null;
}

export interface OrgApiKeyView {
  key_id: string;
  label: string;
  created_at: string;
  revoked: boolean;
  last_used_at: string | null;
  role: "admin" | "member";
}

export interface OrgSSOMemberView {
  subject: string;
  first_seen_at: string;
  last_seen_at: string;
  sign_in_count: number;
}

export interface OrgView {
  org_id: string;
  name: string;
  created_at: string;
  keys: OrgApiKeyView[];
  workspace_roots: string[];
  github_orgs: string[];
  sso_members: OrgSSOMemberView[];
  usage_period: string;
  usage_count: number;
  monthly_request_quota: number;
  plan: string;
  plan_status: string;
  cancel_at_period_end: boolean;
}

export interface BillingPlan {
  id: string;
  name: string;
  description: string;
  price_cents_monthly: number | null;
  billing_status: "active" | "planned";
  monthly_request_quota: number;
  features: string[];
}

export interface BillingPlansResponse {
  plans: BillingPlan[];
}

export interface BillingSummary {
  org_id: string;
  plan: BillingPlan;
  usage_period: string;
  usage_count: number;
  monthly_request_quota: number;
  plan_request_quota: number;
  plan_status: string;
  cancel_at_period_end: boolean;
  has_stripe_customer: boolean;
  has_stripe_subscription: boolean;
}

export interface BillingCheckoutResponse {
  checkout_url: string;
}

export interface BillingPortalResponse {
  portal_url: string;
}

export interface BillingSubscriptionResponse {
  subscription_id: string;
  cancel_at_period_end: boolean;
}

export interface OrgListResponse {
  orgs: OrgView[];
}

export interface OrgCreateResponse {
  org: OrgView;
  api_key: string;
}

export interface OrgKeyIssueResponse {
  key_id: string;
  api_key: string;
}

export interface SSOStatus {
  github_sso: boolean;
  authorize_url: string;
}

export interface SSOSession {
  token: string;
  org_id: string;
  login: string;
}

export type ArtifactKind =
  | "source"
  | "insight"
  | "opportunity"
  | "requirement"
  | "roadmap_item"
  | "experiment"
  | "release"
  | "decision"
  | "benchmark"
  | "comms_event";

export type EvidenceLinkKind =
  | "artifact"
  | "contract"
  | "telemetry"
  | "external";

export interface EvidenceLinkView {
  kind: EvidenceLinkKind;
  ref: string;
  note: string;
  verified_at: string | null;
}

export interface ArtifactView {
  artifact_id: string;
  org_id: string;
  kind: ArtifactKind;
  title: string;
  body: string;
  product: string;
  attrs: Record<string, unknown>;
  links: EvidenceLinkView[];
  created_at: string;
  updated_at: string;
  created_by: string;
}

export interface ArtifactListResponse {
  artifacts: ArtifactView[];
}

export interface OnboardingStep {
  key: string;
  label: string;
  done: boolean;
  detail: string;
  command: string;
}

export interface OnboardingStatus {
  org_id: string;
  steps: OnboardingStep[];
  complete: number;
  total: number;
  next_step: string | null;
  next_command: string;
}

export type AgentWorkflowName = "release-check" | "spec-review";

export interface AgentStep {
  id: string;
  label: string;
  status: "done" | "failed" | "skipped";
  summary: string;
  detail: string | null;
}

export interface AgentRunResult {
  workflow: AgentWorkflowName;
  steps: AgentStep[];
  verdict: string | null;
  headline: string | null;
  narrative_markdown: string | null;
  ship_recommendation: string | null;
  top_risks: string[];
  suggested_spec_edits: string[];
  artifacts: Record<string, unknown>;
}

export interface GithubAppCredentials {
  app_id: number;
  slug: string;
  name: string;
  client_id: string;
  client_secret: string;
  webhook_secret: string;
  pem: string;
}

export interface GithubInstallationToken {
  installation_id: number;
  token: string;
  expires_at: string;
}

export interface PluginTargetInspection {
  target: string;
  manifest_path: string;
  exists: boolean;
  name: string | null;
  version: string | null;
  description: string | null;
  error: string | null;
}

export interface PluginComponent {
  kind: string;
  name: string;
  description: string;
  path: string;
}

export interface PluginInspection {
  targets: PluginTargetInspection[];
  valid: boolean;
  plugin_name: string;
  version: string;
  errors: string[];
  checked_components: string[];
  components: PluginComponent[];
}

export interface McpToolInfo {
  name: string;
  description: string;
}

export interface McpToolsResponse {
  count: number;
  tools: McpToolInfo[];
}

export type ProgressClaimSource = "spec" | "artifact";
export type ProgressCiteState = "verified" | "no-route" | "unverified";
export type ProgressVerdict =
  | "demonstrated"
  | "claimed_only"
  | "contradicted";

export interface ProgressCitationCheck {
  cite: string;
  state: ProgressCiteState;
  detail: string;
}

export interface ProgressClaim {
  claim_id: string;
  source: ProgressClaimSource;
  ref: string;
  section: string;
  text: string;
  marker: string;
  citations: ProgressCitationCheck[];
  fabricated_citations: number;
  verdict: ProgressVerdict;
  reason: string;
}

export interface ProgressReport {
  repo_root: string;
  prd_path: string;
  claims_total: number;
  demonstrated: number;
  claimed_only: number;
  contradicted: number;
  spec_bullets_scanned: number;
  artifact_claims_scanned: number;
  claims: ProgressClaim[];
  engine: string;
}

export type GraphNodeKind = "requirement" | "contract" | "artifact" | "finding";
export type GraphEdgeKind = "cites" | "implements" | "contradicts" | "links" | "evidences";

export interface GraphNode {
  id: string;
  kind: GraphNodeKind;
  label: string;
  detail: string;
  degree: number;
}

export interface GraphEdge {
  src: string;
  dst: string;
  kind: GraphEdgeKind;
  label: string;
}

export interface ExecutionGraph {
  repo_root: string;
  prd_path: string;
  nodes: GraphNode[];
  edges: GraphEdge[];
  node_counts: Record<string, number>;
  edge_counts: Record<string, number>;
  orphans: number;
  engine: string;
}

export type DecisionStatus =
  | "proposed"
  | "accepted"
  | "superseded"
  | "deprecated";

export interface DecisionEntry {
  artifact_id: string;
  title: string;
  status: DecisionStatus;
  product: string;
  superseded_by: string | null;
  supersedes: string[];
  decided_at: string;
  link_count: number;
  verified_links: number;
}

export interface DecisionLogResponse {
  org_id: string;
  entries: DecisionEntry[];
  current: DecisionEntry[];
  historical: DecisionEntry[];
  counts: Record<string, number>;
}

export interface DecisionSupersedeResponse {
  old: ArtifactView;
  new: ArtifactView;
}

export type RiskLevel = "low" | "medium" | "high" | "critical";
export type RiskTrend = "improving" | "stable" | "worsening" | "unknown";

export interface RiskFactor {
  name: string;
  points: number;
  detail: string;
}

export interface RiskCalibration {
  sample_size: number;
  regressions: number;
  base_rate: number;
  brier_score: number | null;
  note: string;
}

export interface RiskPrediction {
  repo_root: string;
  prd_path: string;
  score: number;
  level: RiskLevel;
  probability: number;
  factors: RiskFactor[];
  trend: RiskTrend;
  runs_used: number;
  calibration: RiskCalibration;
  engine: string;
}

export interface ScheduleItem {
  req_id: string;
  section: string;
  text: string;
  duration: number;
  depends_on: string[];
  earliest_start: number;
  earliest_finish: number;
  latest_start: number;
  latest_finish: number;
  slack: number;
  critical: boolean;
}

export interface ScheduleEdge {
  src: string;
  dst: string;
  via: string;
}

export interface SchedulePlan {
  item_count: number;
  edge_count: number;
  items_with_deps: number;
  items_without_deps: number;
  project_duration: number;
  max_parallel_width: number;
  critical_path: string[];
  items: ScheduleItem[];
  edges: ScheduleEdge[];
  cycles: string[][];
  engine: string;
}

export interface PlaybookStepDef {
  id: string;
  label: string;
}

export interface PlaybookStepFailure {
  step_id: string;
  failures: number;
  runs_observed: number;
}

export interface PlaybookStats {
  name: string;
  runs: number;
  verified_runs: number;
  unverified_runs: number;
  failed_runs: number;
  last_verdict: string;
  last_run: string;
  step_failures: PlaybookStepFailure[];
  adjustments: string[];
}

export interface PlaybookEntry {
  name: AgentWorkflowName;
  label: string;
  description: string;
  steps: PlaybookStepDef[];
  stats: PlaybookStats;
}

export interface PlaybookReport {
  configured: boolean;
  playbooks: PlaybookEntry[];
  events_scanned: number;
  note: string;
}

export interface NoisyMetric {
  value: number;
  sensitivity: number;
  noise_scale: number;
  contributing_orgs: number;
}

export interface BenchmarkReport {
  configured: boolean;
  opted_in_orgs: number;
  contributing_orgs: number;
  min_cohort: number;
  released: boolean;
  reason: string;
  caller_opted_in: boolean | null;
  epsilon: number;
  mechanism: string;
  metrics: Record<string, NoisyMetric>;
  note: string;
}

export interface BenchmarkOptInResult {
  org_id: string;
  opted_in: boolean;
  artifact_id: string;
}

export interface AgentBenchTaskInfo {
  id: string;
  label: string;
  prompt: string;
  required_tools: string[];
  efficient_calls: number;
}

export interface AgentToolCallRecord {
  tool: string;
  is_error: boolean;
  arguments: Record<string, unknown>;
}

export interface AgentTranscript {
  agent: string;
  task_id: string;
  calls: AgentToolCallRecord[];
  final_answer: string;
  latency_ms: number | null;
  cost_usd: number | null;
}

export interface AgentTaskScore {
  task_id: string;
  agent: string;
  score: number;
  tool_coverage: number;
  call_validity: number;
  verdict_match: number;
  efficiency: number;
  notes: string[];
}

export interface AgentBenchReport {
  task_id: string;
  ground_truth: Record<string, unknown>;
  scores: AgentTaskScore[];
  ranking: string[];
}

export interface AgentBenchHistoryEntry {
  timestamp: string;
  task_id: string;
  transcript_count: number;
  scores: AgentTaskScore[];
}

export interface AgentBenchHistoryResponse {
  configured: boolean;
  entries: AgentBenchHistoryEntry[];
}

export interface AgentLeaderboardRow {
  agent: string;
  tasks_covered: number;
  mean_score: number;
  best_task: string;
  worst_task: string;
  total_runs: number;
  task_scores: Record<string, number>;
}

export interface AgentLeaderboardResponse {
  configured: boolean;
  rows: AgentLeaderboardRow[];
  note: string;
}

export interface CommsOptInResult {
  org_id: string;
  opted_in: boolean;
  artifact_id: string;
}

export interface CommsEventView {
  artifact_id: string;
  provider: string;
  event_type: string;
  occurred_at: string;
  channel: string;
  excerpt: string;
  created_at: string;
}

export interface CommsEventsResponse {
  configured: boolean;
  opted_in: boolean;
  events: CommsEventView[];
  note: string;
}
