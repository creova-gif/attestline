from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

DriftCategory = Literal[
    "fabricated_citation",
    "missing_model",
    "missing_field",
    "type_mismatch",
    "missing_route",
    "method_mismatch",
    "unindexed_adr",
    "missing_telemetry",
    "telemetry_property_mismatch",
]

SeverityLevel = Literal["critical", "high", "medium", "low"]

CompletionStatus = Literal["DONE", "DONE_WITH_CONCERNS", "BLOCKED", "NEEDS_CONTEXT"]

TelemetrySourceKind = Literal[
    "track_event",
    "langfuse",
    "bigquery",
    "posthog",
    "vercel_analytics",
]


class FieldContract(BaseModel):
    model_config = ConfigDict(frozen=True)

    name: str
    type_annotation: str
    required: bool = True
    line: int = Field(ge=1)


class ModelContract(BaseModel):
    model_config = ConfigDict(frozen=True)

    name: str
    file_path: str
    line: int = Field(ge=1)
    base_classes: list[str] = Field(default_factory=list)
    fields: list[FieldContract] = Field(default_factory=list)

    @property
    def citation(self) -> str:
        return f"{self.file_path}:{self.line}"


class RouteContract(BaseModel):
    model_config = ConfigDict(frozen=True)

    method: str
    path: str
    function_name: str
    file_path: str
    line: int = Field(ge=1)
    request_model: str | None = None
    response_model: str | None = None

    @property
    def citation(self) -> str:
        return f"{self.file_path}:{self.line}"


class TelemetryContract(BaseModel):
    model_config = ConfigDict(frozen=True)

    event_name: str
    source_kind: TelemetrySourceKind
    properties: list[str] = Field(default_factory=list)
    file_path: str
    line: int = Field(ge=1)

    @property
    def citation(self) -> str:
        return f"{self.file_path}:{self.line}"


class ADRContract(BaseModel):
    model_config = ConfigDict(frozen=True)

    adr_id: str
    title: str
    status: str
    file_path: str
    line: int = Field(ge=1)

    @property
    def citation(self) -> str:
        return f"{self.file_path}:{self.line}"


class RepoMap(BaseModel):
    model_config = ConfigDict(frozen=True)

    repo_root: str
    models: list[ModelContract] = Field(default_factory=list)
    routes: list[RouteContract] = Field(default_factory=list)
    telemetry: list[TelemetryContract] = Field(default_factory=list)
    adrs: list[ADRContract] = Field(default_factory=list)
    indexed_files: list[str] = Field(default_factory=list)


class DriftFinding(BaseModel):
    model_config = ConfigDict(frozen=True)

    category: DriftCategory
    severity: SeverityLevel
    spec_reference: str
    code_citation: str | None = None
    message: str
    remediation: str


class SpecAlignmentScore(BaseModel):
    model_config = ConfigDict(frozen=True)

    overall_score: int = Field(ge=0, le=100)
    deterministic_score: int = Field(ge=0, le=100)
    workflow_score: int = Field(ge=0, le=100)
    has_acceptance_cards: bool
    has_rollback_section: bool
    has_out_of_scope_section: bool
    has_adr_references: bool


class DriftReport(BaseModel):
    model_config = ConfigDict(frozen=True)

    prd_path: str
    status: CompletionStatus
    alignment_score: SpecAlignmentScore
    total_spec_contracts: int = Field(ge=0)
    matched_contracts: int = Field(ge=0)
    total_citations_checked: int = Field(ge=0)
    fabricated_citations_count: int = Field(ge=0)
    findings: list[DriftFinding] = Field(default_factory=list)


class FixPrdResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    prd_path: str
    updated_markdown: str
    fixed_citations_count: int = Field(ge=0)
    fixed_types_count: int = Field(ge=0)
    applied: bool = False


class PRImpactItem(BaseModel):
    model_config = ConfigDict(frozen=True)

    contract_kind: Literal["model", "route", "telemetry", "adr"]
    name: str
    citation: str
    referenced_in_prd: bool


class PRImpactReport(BaseModel):
    model_config = ConfigDict(frozen=True)

    prd_path: str
    org_id: str = "default"
    touched_contracts: list[PRImpactItem] = Field(default_factory=list)
    impacted_prd_references: list[str] = Field(default_factory=list)
    drift_report: DriftReport
    markdown_comment: str


class PluginValidationResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    valid: bool
    plugin_name: str
    version: str
    errors: list[str] = Field(default_factory=list)
    checked_components: list[str] = Field(default_factory=list)


class PluginComponent(BaseModel):
    """A single plugin component (skill, agent, or rule) discovered on disk."""

    model_config = ConfigDict(frozen=True)

    kind: str
    name: str
    description: str
    path: str


class PluginTargetInspection(BaseModel):
    """Inspection result for one plugin target (.cursor-plugin / .claude-plugin)."""

    model_config = ConfigDict(frozen=True)

    target: str
    manifest_path: str
    exists: bool
    name: str | None = None
    version: str | None = None
    description: str | None = None
    error: str | None = None


class PluginInspection(BaseModel):
    """Full plugin inspection: per-target manifests, components, validation."""

    model_config = ConfigDict(frozen=True)

    targets: list[PluginTargetInspection] = Field(default_factory=list)
    valid: bool = False
    plugin_name: str = "unknown"
    version: str = "0.0.0"
    errors: list[str] = Field(default_factory=list)
    checked_components: list[str] = Field(default_factory=list)
    components: list[PluginComponent] = Field(default_factory=list)


class SemanticEvalResult(BaseModel):
    """Deterministic benchmark of semantic claim extraction and citation verification."""

    model_config = ConfigDict(frozen=True)

    passed: bool
    seeded_claims: int = Field(ge=0)
    extracted_claims: int = Field(ge=0)
    seeded_fabricated_citations: int = Field(ge=0)
    rejected_fabricated_citations: int = Field(ge=0)
    unflagged_fabricated_citations: int = Field(ge=0)
    coverage_score: int = Field(ge=0, le=100)


class EvalBenchmarkResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    passed: bool
    seeded_mismatches: int = Field(ge=0)
    detected_mismatches: int = Field(ge=0)
    recall: float = Field(ge=0.0, le=1.0)
    seeded_fabricated_citations: int = Field(ge=0)
    detected_fabricated_citations: int = Field(ge=0)
    unflagged_fabricated_citations: int = Field(ge=0)
    alignment_score: int = Field(ge=0, le=100)
    semantic: SemanticEvalResult | None = None


class EvalCaseResult(BaseModel):
    """One deterministic eval case: seeded fixture, assertions, metrics."""

    model_config = ConfigDict(frozen=True)

    name: str
    passed: bool
    detail: str = ""
    metrics: dict[str, float | int | str] = Field(default_factory=dict)


class EvalSuiteResult(BaseModel):
    """Aggregate result of the deterministic eval suite."""

    model_config = ConfigDict(frozen=True)

    passed: bool
    cases_passed: int = Field(ge=0)
    cases_total: int = Field(ge=0)
    cases: list[EvalCaseResult] = Field(default_factory=list)


BenchmarkEnvironment = Literal["synthetic", "laboratory", "pilot", "production"]


class BenchmarkRunResult(BaseModel):
    """One recorded product-benchmark run — a schema-versioned artifact.

    Written to ``benchmarks/results/`` so runs are reproducible and
    comparable across versions (moat-gate evidence: M3 = reproducible
    benchmark). ``environment`` is the honesty tier required by
    ``docs/evaluation/EVALUATION_METHODOLOGY.md`` — synthetic results are
    never presented as production proof.
    """

    model_config = ConfigDict(frozen=True)

    schema_version: int = Field(default=1, ge=1)
    recorded_at: str  # UTC ISO-8601
    environment: BenchmarkEnvironment = "laboratory"
    attestline_version: str
    git_sha: str | None = None
    repo_root_label: str = ""
    eval_passed: bool
    eval_recall: float = Field(ge=0.0, le=1.0)
    detected_mismatches: int = Field(ge=0)
    seeded_mismatches: int = Field(ge=0)
    unflagged_fabricated_citations: int = Field(ge=0)
    alignment_score: int = Field(ge=0, le=100)
    suite_passed: bool
    suite_cases_passed: int = Field(ge=0)
    suite_cases_total: int = Field(ge=0)
    cold_index_ms: float = Field(ge=0.0)
    warm_cache_ms: float = Field(ge=0.0)
    cache_speedup_ratio: float = Field(ge=0.0)
    drift_audit_ms: float = Field(ge=0.0)
    files_indexed: int = Field(ge=0)
    contracts_indexed: int = Field(ge=0)
    dataset_manifest_ok: bool | None = None
    dataset_cases_passed: int | None = Field(default=None, ge=0)
    dataset_cases_total: int | None = Field(default=None, ge=0)
    dataset_version: str | None = None


class BenchmarkDelta(BaseModel):
    """Current run vs the previous recorded run of the same tier."""

    model_config = ConfigDict(frozen=True)

    previous_recorded_at: str
    previous_git_sha: str | None = None
    recall_delta: float
    cold_index_ms_delta: float
    drift_audit_ms_delta: float
    regressions: list[str] = Field(default_factory=list)


class AgentBenchTaskInfo(BaseModel):
    """Public description of one agent benchmark task."""

    model_config = ConfigDict(frozen=True)

    id: str
    label: str
    prompt: str
    required_tools: list[str] = Field(default_factory=list)
    efficient_calls: int = Field(ge=1)


class AgentToolCallRecord(BaseModel):
    """One tool call observed in an agent transcript."""

    model_config = ConfigDict(frozen=True)

    tool: str
    is_error: bool = False
    arguments: dict[str, object] = Field(default_factory=dict)


class AgentTranscript(BaseModel):
    """A recorded agent run: tool calls plus the final answer text."""

    model_config = ConfigDict(frozen=True)

    agent: str
    task_id: str
    calls: list[AgentToolCallRecord] = Field(default_factory=list)
    final_answer: str = ""
    latency_ms: int | None = Field(default=None, ge=0)
    cost_usd: float | None = Field(default=None, ge=0.0)


class AgentTaskScore(BaseModel):
    """Deterministic score for one transcript on one benchmark task."""

    model_config = ConfigDict(frozen=True)

    task_id: str
    agent: str
    score: int = Field(ge=0, le=100)
    tool_coverage: float = Field(ge=0.0, le=1.0)
    call_validity: float = Field(ge=0.0, le=1.0)
    verdict_match: float = Field(ge=0.0, le=1.0)
    efficiency: float = Field(ge=0.0, le=1.0)
    notes: list[str] = Field(default_factory=list)


class AgentBenchReport(BaseModel):
    """Scored comparison of agent transcripts on one benchmark task."""

    model_config = ConfigDict(frozen=True)

    task_id: str
    ground_truth: dict[str, object] = Field(default_factory=dict)
    scores: list[AgentTaskScore] = Field(default_factory=list)
    ranking: list[str] = Field(default_factory=list)


class AgentBenchHistoryEntry(BaseModel):
    """One persisted agent-benchmark scoring run (audit-derived)."""

    model_config = ConfigDict(frozen=True)

    timestamp: str
    task_id: str
    transcript_count: int = Field(ge=0)
    scores: list[AgentTaskScore] = Field(default_factory=list)


class AgentBenchHistoryResponse(BaseModel):
    """History of agent-benchmark scoring runs for an org."""

    model_config = ConfigDict(frozen=True)

    configured: bool
    entries: list[AgentBenchHistoryEntry] = Field(default_factory=list)


class AgentLeaderboardRow(BaseModel):
    """One agent's aggregated standing across benchmark tasks."""

    model_config = ConfigDict(frozen=True)

    agent: str
    tasks_covered: int = Field(ge=0)
    mean_score: float = Field(ge=0.0, le=100.0)
    best_task: str = ""
    worst_task: str = ""
    total_runs: int = Field(ge=0)
    task_scores: dict[str, int] = Field(default_factory=dict)


class AgentLeaderboardResponse(BaseModel):
    """Cross-agent leaderboard aggregated from scoring history."""

    model_config = ConfigDict(frozen=True)

    configured: bool
    rows: list[AgentLeaderboardRow] = Field(default_factory=list)
    note: str = ""


SemanticClaimKind = Literal["obligation", "prohibition", "threshold", "behavior"]
SemanticVerdict = Literal["implemented", "partial", "missing", "unknown"]
SemanticMethod = Literal["claude", "deterministic"]


class SpecClaim(BaseModel):
    """A normative, code-verifiable statement extracted from a spec document."""

    model_config = ConfigDict(frozen=True)

    claim_id: str
    section: str
    text: str
    kind: SemanticClaimKind
    line: int = Field(ge=1)


class EvidenceCitation(BaseModel):
    """A ``file:line`` evidence pointer with repository-verified provenance."""

    model_config = ConfigDict(frozen=True)

    path: str
    line: int = Field(ge=1)
    verified: bool


class SemanticClaimVerdict(BaseModel):
    """The audit outcome for one spec claim.

    ``unverified_citations`` records evidence the model cited that did not
    verify against the repository — kept visible instead of silently dropped
    so hallucinated evidence is itself reported.
    """

    model_config = ConfigDict(frozen=True)

    claim: SpecClaim
    verdict: SemanticVerdict
    confidence: float = Field(ge=0.0, le=1.0)
    rationale: str
    evidence: list[EvidenceCitation] = Field(default_factory=list)
    unverified_citations: list[str] = Field(default_factory=list)


class SemanticDriftReport(BaseModel):
    """Behavioral drift audit: spec claims vs. code evidence.

    ``coverage_score`` is implemented verdicts over judged claims; claims the
    model could not assess (``unknown``) count against coverage.
    """

    model_config = ConfigDict(frozen=True)

    prd_path: str
    method: SemanticMethod
    claims: list[SemanticClaimVerdict] = Field(default_factory=list)
    implemented_count: int = Field(ge=0)
    partial_count: int = Field(ge=0)
    missing_count: int = Field(ge=0)
    unknown_count: int = Field(ge=0)
    rejected_citations_count: int = Field(ge=0)
    coverage_score: int = Field(ge=0, le=100)
