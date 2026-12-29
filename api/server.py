from __future__ import annotations

import asyncio
import contextvars
import hashlib
import hmac
import importlib
import json
import logging
import os
import re
import threading
import time
import uuid
from collections import OrderedDict, deque
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any
from urllib.parse import parse_qs

from fastapi import (
    BackgroundTasks,
    Cookie,
    FastAPI,
    Header,
    HTTPException,
    Response,
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import (
    HTMLResponse,
    JSONResponse,
    PlainTextResponse,
    RedirectResponse,
)
from pydantic import ValidationError

from api import (
    AgentBenchRunRequest,
    AgentBenchScoreRequest,
    AgentRunRequest,
    ArtifactCreateRequest,
    ArtifactFreshnessResponse,
    ArtifactIngestRequest,
    ArtifactIngestResponse,
    ArtifactLinkRequest,
    ArtifactListResponse,
    ArtifactScoresResponse,
    ArtifactUpdateRequest,
    ArtifactView,
    AuditLogResponse,
    AuditRunsResponse,
    BenchmarkOptInRequest,
    BillingCheckoutRequest,
    BillingCheckoutResponse,
    BillingPortalRequest,
    BillingPortalResponse,
    BillingSubscriptionRequest,
    BillingSubscriptionResponse,
    BillingWebhookResponse,
    CanvasRequest,
    ChecklistRequest,
    CommsOptInRequest,
    DecisionLogResponse,
    DecisionSupersedeRequest,
    DecisionSupersedeResponse,
    DriftAuditRequest,
    EvidenceLinkView,
    ExecutionGraphRequest,
    ExperimentReportResponse,
    FederateRequest,
    FederateResponse,
    FieldDefinitionView,
    FieldListResponse,
    FieldUpsertRequest,
    FixPrdRequest,
    FlagAuditRequest,
    GitHubManifestConversionRequest,
    GitHubWebhookPayload,
    HandoffRequest,
    HandoffResponse,
    IndexRequest,
    OrgApiKeyView,
    OrgCreateRequest,
    OrgCreateResponse,
    OrgDashboardSummary,
    OrgGitHubOrgsRequest,
    OrgKeyIssueRequest,
    OrgKeyIssueResponse,
    OrgListResponse,
    OrgQuotaRequest,
    OrgRootRemoveRequest,
    OrgRootsRequest,
    OrgSSOMemberView,
    OrgView,
    ProgressVerifyRequest,
    PublishCommentRequest,
    PublishProvidersResponse,
    ReadinessReportResponse,
    ReleaseNotesRequest,
    ScopeCoverageRequest,
    SemanticAuditRequest,
    SSOSelectRequest,
    SSOSessionResponse,
    SSOStatusResponse,
    SummarizeRequest,
    TelemetryAuditRequest,
    TelemetryVerifyRequest,
    TicketAuditRequest,
    VerdictSubmissionEntry,
    VerdictSubmissionHistoryResponse,
    VerdictSubmissionRequest,
    VerdictSubmissionResponse,
    compute_pr_impact,
    parse_jira_webhook_issue,
    parse_linear_webhook_issue,
    verify_github_signature,
    verify_jira_signature,
    verify_linear_signature,
)
from attestline.agent_bench import (
    bench_task_catalog,
    build_agent_leaderboard,
    compute_ground_truth,
    get_bench_task,
    run_reference_agent,
    score_agent_runs,
)
from attestline.artifacts import (
    Artifact,
    ArtifactStore,
    ArtifactStoreError,
    EvidenceLink,
    check_link_freshness,
    default_artifact_store,
    effective_fields,
    purge_org_artifacts,
    verify_evidence_link,
)
from attestline.audit_log import (
    AuditEvent,
    AuditStore,
    AuditStoreLogHandler,
    default_audit_store,
)
from attestline.benchmarks import (
    BenchmarkOptIn,
    BenchmarkReport,
    benchmark_opt_in,
    benchmark_report,
    set_benchmark_opt_in,
)
from attestline.billing import (
    BillingError,
    BillingSummary,
    billing_summary,
    create_checkout_session,
    create_portal_session,
    effective_request_quota,
    get_plan,
    handle_stripe_event,
    list_plans,
    set_cancel_at_period_end,
    stripe_price_id,
    stripe_secret_key,
    stripe_webhook_secret,
    verify_stripe_signature,
)
from attestline.checklists import EdgeCaseChecklist, generate_edge_case_checklist
from attestline.comms import (
    CommsEventsResponse,
    CommsOptIn,
    comms_opt_in,
    list_comms_events,
    notion_challenge,
    parse_notion_event,
    parse_slack_event,
    record_comms_event,
    set_comms_opt_in,
    slack_challenge,
    verify_notion_signature,
    verify_slack_signature,
)
from attestline.decisions import decision_log, supersede_decision
from attestline.drift import check_spec_drift, fix_prd_markdown
from attestline.embeddings import default_embedder
from attestline.execution_graph import ExecutionGraph, build_execution_graph
from attestline.experiments import compute_experiment
from attestline.feature_flags import (
    FlagAuditReport,
    audit_feature_flags_and_rollout,
    extract_feature_flags,
)
from attestline.federation import merge_repo_maps
from attestline.feedback import (
    EXPORT_SCHEMA,
    VerdictSubmissionRecord,
    VerdictSubmissionStore,
    default_submission_store,
)
from attestline.fields import (
    FieldDefinition,
    FieldDefinitionError,
    coerce_attrs_for_fields,
    validate_attrs_against_fields,
)
from attestline.github_app import (
    GITHUB_API_BASE,
    GitHubAppAuth,
    GitHubAppCredentials,
    GitHubAppError,
    GitHubInstallationToken,
    build_app_manifest,
    default_github_app,
    exchange_manifest_code,
)
from attestline.github_pr_automation import (
    DEFAULT_CHECK_RUN_NAME,
    DEFAULT_PRD_CANDIDATES,
    PR_AUTOMATION_ACTIONS,
    GitHubAutomationError,
    build_repo_client,
    run_pull_request_automation,
)
from attestline.handoff import (
    HandoffError,
    KeelwayGateway,
    configured_keelway_tool,
    default_keelway_gateway,
    handoff_requirement,
)
from attestline.ingest import IngestError, parse_feedback
from attestline.llm import (
    LLMClient,
    PMDriftSummary,
    default_llm_client,
    summarize_drift_report,
)
from attestline.mcp_server import RepoIndexCache, list_mcp_tool_definitions
from attestline.models import (
    AgentBenchHistoryEntry,
    AgentBenchHistoryResponse,
    AgentBenchReport,
    AgentBenchTaskInfo,
    AgentLeaderboardResponse,
    AgentTaskScore,
    AgentTranscript,
    DriftReport,
    FixPrdResult,
    PRImpactReport,
    RepoMap,
    SemanticDriftReport,
)
from attestline.onboarding import OnboardingStatus, compute_onboarding
from attestline.playbooks import PlaybookReport, build_playbook_report
from attestline.plugin_validator import inspect_plugins
from attestline.prd import PRDDraft, draft_prd
from attestline.publisher import (
    PublishResult,
    publish_github_pr_comment,
    publish_jira_comment,
    publish_linear_comment,
)
from attestline.readiness import compute_readiness
from attestline.release_notes import (
    ReleaseNotesReport,
    ScopeCoverageDetail,
    compute_scope_coverage,
    compute_scope_coverage_detail,
    generate_release_notes_and_coverage,
)
from attestline.risk import RiskPrediction, predict_risk
from attestline.roadmap import RoadmapView, compute_roadmap
from attestline.run_history import (
    AuditRunRecord,
    RunHistoryStore,
    default_run_history_store,
    record_from_drift_report,
)
from attestline.schedule import SchedulePlan, compute_schedule
from attestline.scoring import PriorityScore, score_artifact
from attestline.semantic_drift import audit_semantic_drift
from attestline.sso import (
    SESSION_PREFIX,
    SSOError,
    build_authorize_url,
    default_sso_config,
    exchange_code,
    fetch_user_login,
    fetch_user_org_slugs,
    mint_pre_session,
    mint_session,
    new_state,
    verify_pre_session,
    verify_session,
    verify_state,
)
from attestline.telemetry_audit import (
    TelemetryAuditReport,
    audit_telemetry_alignment,
)
from attestline.telemetry_connectors import (
    ConnectorFetchError,
    fetch_telemetry_events,
)
from attestline.telemetry_verify import (
    TelemetryVerificationReport,
    verify_telemetry_samples,
)
from attestline.tenancy import (
    _ORG_ID_RE,
    DEFAULT_ORG_ID,
    ENV_ORG_BACKEND,
    Org,
    OrgRegistryError,
    OrgStore,
    default_org_registry,
    parse_org_key,
    seconds_until_next_usage_period,
)
from attestline.tickets import TicketSyncReport, audit_ticket_against_repo
from attestline.verification import ProgressReport, verify_progress
from attestline.workflows import AgentRunResult, run_workflow
from web.canvas import render_split_pane_canvas

if TYPE_CHECKING:
    from fastapi import Request as FastAPIRequest

    WebhookRequest = FastAPIRequest[Any]
else:
    from fastapi import Request as WebhookRequest

MAX_REQUEST_BYTES = 2 * 1024 * 1024  # 2_097_152 bytes
MAX_WEBHOOK_BYTES = MAX_REQUEST_BYTES

MAX_REPO_FILE_BYTES = 256 * 1024
logger = logging.getLogger(__name__)
audit_logger = logging.getLogger("attestline.audit")

_request_id_ctx: contextvars.ContextVar[str] = contextvars.ContextVar(
    "attestline_request_id", default=""
)


_audit_log_handler: AuditStoreLogHandler | None = None


def _configure_audit_log_handler(store: AuditStore | None) -> None:
    """Attach/detach the store-backed handler on the attestline.audit logger.

    The org registry emits lifecycle records via ``logger.info``, so when a
    store is configured the channel's level drops to INFO to let them reach
    the handler; without a store the channel keeps its default level and
    those records stay suppressed, matching prior behavior.
    """
    global _audit_log_handler
    if _audit_log_handler is not None:
        audit_logger.removeHandler(_audit_log_handler)
        _audit_log_handler = None
    if store is not None:
        audit_logger.setLevel(logging.INFO)
        _audit_log_handler = AuditStoreLogHandler(store)
        audit_logger.addHandler(_audit_log_handler)


def _sanitize_audit_value(value: object) -> str:
    """Collapse whitespace so a value cannot open a new key= token."""
    return re.sub(r"\s+", "_", str(value))


def _audit(event: str, **fields: object) -> None:
    """Emit a structured security-audit line on the attestline.audit logger.

    Fields are rendered as key=value pairs. Credential material (tokens,
    signatures, secrets) must never be passed here. When the event fires
    inside a request, the request id is attached so audit lines correlate
    with the request log and the X-Request-ID response header. When an audit
    store is configured, a handler on the attestline.audit logger persists the
    emitted line for /v1/audit-log — the same funnel that captures the org
    registry's lifecycle records. Handler failures are reported via
    logging.raiseExceptions and never break the request path.

    Two forgery guards apply to every event:

    - ``org_id`` is always emitted first (empty when unattributed), so the
      first-wins parser can never let field *values* supply an org identity —
      values that producers set ahead of any caller-influenced content.
    - Whitespace inside values is collapsed to ``_`` so a caller-influenced
      value like ``"/x org_id=beta"`` cannot open a new ``key=`` token and
      smuggle in fields the producer never set.
    """
    request_id = _request_id_ctx.get()
    if request_id:
        fields = {**fields, "request_id": request_id}
    fields = {"org_id": "", **fields}
    rendered = " ".join(f"{key}={_sanitize_audit_value(value)}" for key, value in fields.items())
    audit_logger.warning("event=%s %s", event, rendered)


async def _read_bounded_webhook_body(request: WebhookRequest) -> bytes:
    raw_content_length = request.headers.get("content-length")
    if raw_content_length is not None:
        try:
            if int(raw_content_length) > MAX_WEBHOOK_BYTES:
                raise HTTPException(status_code=413, detail="Webhook payload exceeds 2MB limit")
        except ValueError:
            pass
    body = await request.body()
    if len(body) > MAX_WEBHOOK_BYTES:
        raise HTTPException(status_code=413, detail="Webhook payload exceeds 2MB limit")
    return body


def _token_matches(provided: str, expected_bytes: bytes) -> bool:
    if not provided:
        return False
    if hmac.compare_digest(provided.encode("utf-8"), expected_bytes):
        return True
    try:
        return hmac.compare_digest(provided.encode("latin-1"), expected_bytes)
    except UnicodeEncodeError:
        return False


def _is_authorized(
    expected_token: str,
    authorization: str,
    x_attestline_token: str,
) -> bool:
    expected_bytes = expected_token.encode("utf-8")
    parts = authorization.strip(" \t").split(None, 1)
    bearer_token = parts[1].strip(" \t") if len(parts) == 2 and parts[0].lower() == "bearer" else ""
    header_token = x_attestline_token.strip(" \t")
    return _token_matches(bearer_token, expected_bytes) or _token_matches(
        header_token, expected_bytes
    )


def _decode_webhook_json(payload_body: bytes, content_type: str) -> Any:
    text = payload_body.decode("utf-8")
    if "application/x-www-form-urlencoded" in content_type.lower():
        form = parse_qs(text, keep_blank_values=True)
        raw_payloads = form.get("payload")
        if not raw_payloads or not raw_payloads[0]:
            raise ValueError("Missing 'payload' field in form-encoded webhook")
        return json.loads(raw_payloads[0])
    return json.loads(text)


def _presented_token(authorization: str, x_attestline_token: str) -> str:
    parts = authorization.strip(" \t").split(None, 1)
    if len(parts) == 2 and parts[0].lower() == "bearer":
        return parts[1].strip(" \t")
    return x_attestline_token.strip(" \t")


def _require_auth(
    api_token: str | None,
    authorization: str,
    x_attestline_token: str,
    org_registry: OrgStore | None = None,
) -> str | None:
    resolved_token = (
        api_token if api_token is not None else os.environ.get("ATTESTLINE_API_TOKEN", "")
    )
    if resolved_token and _is_authorized(resolved_token, authorization, x_attestline_token):
        return None
    if org_registry is not None:
        org_id, assigned = org_registry.resolve_key_metered(
            _presented_token(authorization, x_attestline_token)
        )
        if org_id is not None:
            _enforce_quota_for_org(assigned, org_registry.get_org(org_id))
            return org_id
    presented = _presented_token(authorization, x_attestline_token)
    if presented.startswith(f"{SESSION_PREFIX}_"):
        # SSO session — a member-role credential bound to one org. The org
        # must still exist; a removed org's sessions stop resolving here.
        sso_config = default_sso_config(os.environ, resolved_token or None)
        if sso_config is not None:
            session = verify_session(sso_config, presented)
            # Sessions only authenticate while the registry can confirm the
            # org exists — without it there is no tenant boundary to enforce.
            org = (
                org_registry.get_org(session.org_id)
                if session is not None and org_registry is not None
                else None
            )
            if session is not None and org is not None and org_registry is not None:
                # Sessions meter like key-authenticated requests — an SSO
                # member's traffic counts toward the org's monthly quota.
                # Metering is best-effort: a counter write failure must not
                # deny the request, and enforcement skips on it (fail-open).
                try:
                    assigned = org_registry.record_metered_request(org.org_id)
                except (OSError, OrgRegistryError):
                    _audit("metering_failed", org_id=org.org_id)
                    assigned = 0
                _enforce_quota_for_org(assigned, org_registry.get_org(org.org_id))
                return session.org_id
    if resolved_token or org_registry is not None:
        _audit(
            "auth_failure",
            presented=bool(_presented_token(authorization, x_attestline_token)),
        )
        raise HTTPException(status_code=401, detail="Unauthorized")
    return None


def _enforce_quota_for_org(assigned: int, org: Org | None) -> None:
    """429 when this request's assigned usage slot exceeds the quota.

    ``assigned`` is the counter slot the request's own metered increment
    took — race-precise, unlike re-reading ``org.usage_count``: two
    requests splitting the last slot can't both see the other's increment
    and both get denied. ``None`` org = deleted mid-request, ``0`` =
    unmetered (key path with ``record_use=False`` or a failed session
    write) — quota is never an auth or availability boundary (fail-open).
    """
    if org is None or assigned <= 0:
        return
    quota = org.monthly_request_quota
    if quota <= 0 and stripe_secret_key() is not None:
        # Billing is configured: the org's plan quota is the entitlement
        # (community 10k / team 100k / enterprise unlimited). An explicit
        # monthly_request_quota > 0 remains an admin override.
        quota = effective_request_quota(org)
    if quota <= 0 or assigned <= quota:
        return
    _audit(
        "quota_exceeded",
        org_id=org.org_id,
        quota=quota,
    )
    raise HTTPException(
        status_code=429,
        detail="Monthly request quota exceeded",
        headers={"Retry-After": str(seconds_until_next_usage_period())},
    )


def _require_admin(
    api_token: str | None,
    authorization: str,
    x_attestline_token: str,
    org_registry: OrgStore | None = None,
) -> None:
    """Like _require_auth but rejects organization API keys.

    Deployment-level endpoints (cache management, GitHub App credential
    minting) are admin-only: an org key authenticates but gets 403 here.
    """
    org_id = _require_auth(api_token, authorization, x_attestline_token, org_registry)
    if org_id is not None:
        _audit("admin_denied", org_id=org_id)
        raise HTTPException(
            status_code=403,
            detail="Organization API keys cannot access this endpoint",
        )


def _presented_key_role(
    org_registry: OrgStore,
    presented: str,
    org_id: str,
) -> str:
    """Role of the presented org key — 'member' when it cannot be identified."""
    parsed = parse_org_key(presented)
    org = org_registry.get_org(org_id)
    if parsed is None or org is None:
        return "member"
    for key in org.keys:
        if key.key_id == parsed[0] and not key.revoked:
            return key.role
    return "member"


def _require_org_admin(
    org_id: str,
    api_token: str | None,
    authorization: str,
    x_attestline_token: str,
    org_registry: OrgStore | None = None,
) -> None:
    """Like _require_auth but allows deployment admin OR an org-admin key.

    Org-scoped management endpoints (issue/revoke keys) accept the
    deployment admin token, or an org key whose role is 'admin' *and* whose
    org matches the path's org. Member keys and foreign orgs get 403.
    """
    resolved = _require_auth(api_token, authorization, x_attestline_token, org_registry)
    if resolved is None:
        return
    role = ""
    if org_registry is not None:
        role = _presented_key_role(
            org_registry,
            _presented_token(authorization, x_attestline_token),
            resolved,
        )
    if resolved != org_id or role != "admin":
        _audit("admin_denied", org_id=resolved)
        raise HTTPException(
            status_code=403,
            detail="Requires the deployment admin token or an org-admin key",
        )


def _resolve_allowed_repo_root(
    repo_root: str,
    allowed_workspace_root: Path | None,
    org_id: str | None = None,
    org_registry: OrgStore | None = None,
) -> Path:
    repo_path = Path(repo_root).resolve()
    if allowed_workspace_root is not None and not repo_path.is_relative_to(
        allowed_workspace_root.resolve()
    ):
        # Emit org_id first even when empty so a crafted repo_root containing
        # " org_id=..." cannot inject tenant attribution into this event.
        _audit("repo_root_denied", org_id="", repo_root=repo_path)
        raise HTTPException(status_code=403, detail="Repository root outside allowed workspace")
    if org_id is not None and org_registry is not None:
        org = org_registry.get_org(org_id)
        allowed_roots = [
            Path(root).resolve() for root in (org.workspace_roots if org is not None else [])
        ]
        if not any(repo_path.is_relative_to(root) for root in allowed_roots):
            _audit("repo_root_denied", org_id=org_id, repo_root=repo_path)
            raise HTTPException(
                status_code=403,
                detail="Repository root outside org workspace roots",
            )
    if not repo_path.is_dir():
        raise HTTPException(status_code=404, detail="Repository directory not found")
    return repo_path


def _org_view(org: Org) -> OrgView:
    """Project an org to its API-safe view — key hashes and secrets excluded."""
    return OrgView(
        org_id=org.org_id,
        name=org.name,
        created_at=org.created_at,
        keys=[
            OrgApiKeyView(
                key_id=key.key_id,
                label=key.label,
                created_at=key.created_at,
                revoked=key.revoked,
                last_used_at=key.last_used_at,
                role=key.role,
            )
            for key in org.keys
        ],
        workspace_roots=list(org.workspace_roots),
        github_orgs=list(org.github_orgs),
        sso_members=[
            OrgSSOMemberView(
                subject=member.subject,
                first_seen_at=member.first_seen_at,
                last_seen_at=member.last_seen_at,
                sign_in_count=member.sign_in_count,
            )
            for member in org.sso_members
        ],
        usage_period=org.usage_period,
        usage_count=org.usage_count,
        monthly_request_quota=org.monthly_request_quota,
        plan=org.plan,
        plan_status=org.plan_status,
        cancel_at_period_end=org.cancel_at_period_end,
    )


def _require_org_registry(org_registry: OrgStore | None) -> OrgStore:
    if org_registry is None:
        raise HTTPException(status_code=404, detail="Org registry is not configured")
    return org_registry


def _parse_issued_key_id(api_key: str) -> str:
    parts = api_key.split("_", 2)
    return parts[1] if len(parts) == 3 else ""


def _parse_webhook_dict_and_repo(
    payload_body: bytes,
    content_type: str,
    allowed_workspace_root: Path | None,
) -> tuple[dict[str, Any], Path]:
    try:
        data = _decode_webhook_json(payload_body, content_type)
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if not isinstance(data, dict):
        raise HTTPException(status_code=422, detail="Webhook payload must be a JSON object")
    raw_repo_root = data.get("repo_root", ".")
    repo_root = raw_repo_root if isinstance(raw_repo_root, str) else "."
    root = _resolve_allowed_repo_root(repo_root, allowed_workspace_root)
    return data, root


class _SlidingWindowRateLimiter:
    """Thread-safe bounded-LRU per-client sliding-window rate limiter."""

    def __init__(
        self,
        max_requests: int,
        window_seconds: float = 60.0,
        max_clients: int = 10_000,
    ) -> None:
        if max_requests <= 0:
            raise ValueError("max_requests must be a positive integer")
        if window_seconds <= 0:
            raise ValueError("window_seconds must be positive")
        if max_clients < 1:
            raise ValueError("max_clients must be at least 1")
        self._max_requests = max_requests
        self._window_seconds = window_seconds
        self._max_clients = max_clients
        self._lock = threading.Lock()
        self._buckets: OrderedDict[str, deque[float]] = OrderedDict()

    def allow(self, client_key: str) -> bool:
        """Return True if the request is within the rate limit, False otherwise."""
        now = time.monotonic()
        cutoff = now - self._window_seconds
        with self._lock:
            timestamps = self._buckets.get(client_key)
            if timestamps is None:
                timestamps = deque()
                self._buckets[client_key] = timestamps
                if len(self._buckets) > self._max_clients:
                    self._buckets.popitem(last=False)
            else:
                self._buckets.move_to_end(client_key)
            while timestamps and timestamps[0] <= cutoff:
                timestamps.popleft()
            if len(timestamps) >= self._max_requests:
                return False
            timestamps.append(now)
            return True


class _DeliveryDeduplicator:
    """Thread-safe bounded FIFO/LRU webhook delivery ID deduplicator."""

    def __init__(self, max_entries: int = 1024) -> None:
        if max_entries <= 0:
            raise ValueError("max_entries must be a positive integer")
        self._max_entries = max_entries
        self._lock = threading.Lock()
        self._seen: OrderedDict[str, None] = OrderedDict()

    def mark_if_new(self, delivery_id: str) -> bool:
        """Record delivery_id if unseen; return True if new, False if duplicate."""
        with self._lock:
            if delivery_id in self._seen:
                self._seen.move_to_end(delivery_id)
                return False
            self._seen[delivery_id] = None
            if len(self._seen) > self._max_entries:
                self._seen.popitem(last=False)
            return True


def _parse_github_pr_target(target: str) -> tuple[str, int]:
    """Parse an 'owner/repo#pr_number' target string for GitHub PR publishing."""
    repo_part, sep, pr_part = target.strip().partition("#")
    if not sep or "/" not in repo_part or not pr_part.isdigit():
        raise ValueError("GitHub publish target must be formatted as 'owner/repo#pr_number'")
    owner, _, repo = repo_part.partition("/")
    if not owner or not repo or "/" in repo:
        raise ValueError("GitHub publish target must be formatted as 'owner/repo#pr_number'")
    pr_number = int(pr_part)
    if pr_number <= 0:
        raise ValueError("GitHub PR number must be a positive integer")
    return f"{owner}/{repo}", pr_number


def _resolve_publish_token(primary_env: str, fallback_env: str) -> str | None:
    for env_name in (primary_env, fallback_env):
        value = os.environ.get(env_name, "").strip()
        if value:
            return value
    return None


def _dispatch_publish(payload: PublishCommentRequest) -> PublishResult:
    """Dispatch a comment publish request to the configured provider."""
    if payload.provider == "github":
        repo_full_name, pr_number = _parse_github_pr_target(payload.target)
        token = (
            None
            if payload.dry_run
            else _resolve_publish_token("GITHUB_TOKEN", "ATTESTLINE_GITHUB_TOKEN")
        )
        return publish_github_pr_comment(
            repo_full_name,
            pr_number,
            payload.body,
            token=token,
            dry_run=payload.dry_run,
        )
    if payload.provider == "linear":
        issue_id = payload.target.strip()
        if not issue_id:
            raise ValueError("Linear issue_id target must not be empty")
        api_key = (
            None
            if payload.dry_run
            else _resolve_publish_token("LINEAR_API_KEY", "ATTESTLINE_LINEAR_API_KEY")
        )
        return publish_linear_comment(
            issue_id,
            payload.body,
            api_key=api_key,
            dry_run=payload.dry_run,
        )
    issue_key = payload.target.strip()
    if not issue_key:
        raise ValueError("Jira issue_key target must not be empty")
    if not payload.jira_base_url or not payload.jira_base_url.strip():
        raise ValueError("jira_base_url is required when publishing to Jira")
    bearer_token = (
        None
        if payload.dry_run
        else _resolve_publish_token("JIRA_API_TOKEN", "ATTESTLINE_JIRA_API_TOKEN")
    )
    return publish_jira_comment(
        payload.jira_base_url.strip(),
        issue_key,
        payload.body,
        bearer_token=bearer_token,
        dry_run=payload.dry_run,
    )


def _resolve_rate_limit(rate_limit_per_minute: int | None) -> int | None:
    """Resolve effective per-minute rate limit from argument or environment."""
    if rate_limit_per_minute is not None:
        if rate_limit_per_minute <= 0:
            raise ValueError("rate_limit_per_minute must be a positive integer")
        return rate_limit_per_minute
    raw_env = os.environ.get("ATTESTLINE_RATE_LIMIT_PER_MIN", "").strip()
    if not raw_env:
        return None
    try:
        parsed = int(raw_env)
    except ValueError:
        return None
    if parsed <= 0:
        return None
    return parsed


def _extract_client_ip(request: WebhookRequest, *, trust_proxy: bool) -> str:
    """Resolve client IP from X-Forwarded-For when trust_proxy is enabled."""
    if trust_proxy:
        forwarded_for = request.headers.get("x-forwarded-for", "").strip()
        if forwarded_for:
            first_ip = forwarded_for.split(",", 1)[0].strip()
            if first_ip:
                return first_ip
    return request.client.host if request.client is not None else "unknown"


def create_app(
    *,
    webhook_secret: str | None = None,
    linear_webhook_secret: str | None = None,
    jira_webhook_secret: str | None = None,
    allowed_workspace_root: Path | None = None,
    api_token: str | None = None,
    repo_cache: RepoIndexCache | None = None,
    rate_limit_per_minute: int | None = None,
    trust_proxy: bool | None = None,
    cors_origins: list[str] | None = None,
    llm_client: LLMClient | None = None,
    github_app: GitHubAppAuth | None = None,
    github_api_base: str | None = None,
    auto_run_pull_requests: bool | None = None,
    pr_failure_comments: bool | None = None,
    org_registry: OrgStore | None = None,
    audit_store: AuditStore | None = None,
    run_history_store: RunHistoryStore | None = None,
    verdict_store: VerdictSubmissionStore | None = None,
    artifact_store: ArtifactStore | None = None,
    keelway_gateway: KeelwayGateway | None = None,
) -> FastAPI:
    """Create and configure the Attestline FastAPI application."""
    resolved_audit_store = audit_store if audit_store is not None else default_audit_store()
    resolved_run_history_store = (
        run_history_store if run_history_store is not None else default_run_history_store()
    )
    resolved_verdict_store = (
        verdict_store if verdict_store is not None else default_submission_store()
    )
    _configure_audit_log_handler(resolved_audit_store)
    fastapi_app = FastAPI(title="Attestline API")
    cache = repo_cache if repo_cache is not None else RepoIndexCache()
    org_registry = org_registry if org_registry is not None else default_org_registry()
    artifact_store = artifact_store if artifact_store is not None else default_artifact_store()
    # Resolve the token the same way _require_auth does so the SSO signing
    # secret (derived from the API token when ATTESTLINE_SSO_SECRET is unset)
    # matches between minting (callback/select) and verification (_require_auth).
    resolved_api_token = (
        api_token if api_token is not None else os.environ.get("ATTESTLINE_API_TOKEN", "")
    ) or None
    sso_config = default_sso_config(os.environ, resolved_api_token)
    effective_llm_client = llm_client if llm_client is not None else default_llm_client()
    effective_keelway_gateway = (
        keelway_gateway if keelway_gateway is not None else default_keelway_gateway()
    )
    effective_embedder = default_embedder()
    effective_github_app = github_app if github_app is not None else default_github_app()
    effective_github_api_base = (
        github_api_base or os.environ.get("ATTESTLINE_GITHUB_API_BASE") or GITHUB_API_BASE
    )
    effective_pr_automation = (
        auto_run_pull_requests
        if auto_run_pull_requests is not None
        else os.environ.get("ATTESTLINE_GITHUB_APP_AUTO_RUN", "1").strip().lower()
        not in {"0", "false", "no"}
    )
    effective_pr_comments = (
        pr_failure_comments
        if pr_failure_comments is not None
        else os.environ.get("ATTESTLINE_GITHUB_APP_PR_COMMENTS", "1").strip().lower()
        not in {"0", "false", "no"}
    )
    effective_rate_limit = _resolve_rate_limit(rate_limit_per_minute)
    effective_trust_proxy = (
        trust_proxy
        if trust_proxy is not None
        else os.environ.get("ATTESTLINE_TRUST_PROXY", "").strip().lower() in {"1", "true", "yes"}
    )
    raw_cors_origins = (
        cors_origins
        if cors_origins is not None
        else os.environ.get("ATTESTLINE_CORS_ORIGINS", "").split(",")
    )
    effective_cors_origins = [origin.strip() for origin in raw_cors_origins if origin.strip()]
    if effective_cors_origins:
        fastapi_app.add_middleware(
            CORSMiddleware,
            allow_origins=effective_cors_origins,
            allow_credentials=False,
            allow_methods=["GET", "POST", "OPTIONS"],
            allow_headers=[
                "Authorization",
                "Content-Type",
                "X-Attestline-Token",
                "X-Request-ID",
            ],
        )
    rate_limiter = (
        _SlidingWindowRateLimiter(effective_rate_limit)
        if effective_rate_limit is not None
        else None
    )
    delivery_deduplicator = _DeliveryDeduplicator()
    metrics_lock = threading.Lock()
    total_requests = 0
    error_requests = 0
    rate_limited_requests = 0
    webhook_duplicate_deliveries = 0

    def _check_duplicate_delivery(provider: str, raw_delivery_id: str) -> dict[str, str] | None:
        nonlocal webhook_duplicate_deliveries
        delivery_id = raw_delivery_id.strip()
        if delivery_id and not delivery_deduplicator.mark_if_new(f"{provider}:{delivery_id}"):
            with metrics_lock:
                webhook_duplicate_deliveries += 1
            return {"status": "duplicate", "delivery_id": delivery_id}
        return None

    @fastapi_app.middleware("http")
    async def request_context_middleware(
        request: WebhookRequest,
        call_next: Callable[[WebhookRequest], Awaitable[Response]],
    ) -> Response:
        nonlocal total_requests, error_requests, rate_limited_requests
        # Strip whitespace so a caller cannot inject key=value tokens into
        # audit-log fields via the request id (e.g. "r org_id=beta").
        incoming_id = "".join(request.headers.get("x-request-id", "").split())
        request_id = incoming_id or str(uuid.uuid4())
        request.state.request_id = request_id
        _request_id_ctx.set(request_id)
        start = time.perf_counter()

        is_probe = request.method == "GET" and request.url.path in {"/health", "/readyz"}
        rate_limited = False
        if rate_limiter is not None and not is_probe:
            bucket_key: str | None = None
            if org_registry is not None:
                presented = _presented_token(
                    request.headers.get("authorization", ""),
                    request.headers.get("x-attestline-token", ""),
                )
                if presented:
                    resolved_org = await asyncio.to_thread(
                        org_registry.resolve_key, presented, record_use=False
                    )
                    if resolved_org is not None:
                        bucket_key = f"org:{resolved_org}"
                    elif presented.startswith(f"{SESSION_PREFIX}_") and (sso_config is not None):
                        # SSO sessions resolve to their org's bucket too so a
                        # shared proxy IP can't pool or starve tenants.
                        sso_session = verify_session(sso_config, presented)
                        if sso_session is not None and (
                            org_registry.get_org(sso_session.org_id) is not None
                        ):
                            bucket_key = f"org:{sso_session.org_id}"
            if bucket_key is None:
                bucket_key = "ip:" + _extract_client_ip(request, trust_proxy=effective_trust_proxy)
            if not rate_limiter.allow(bucket_key):
                rate_limited = True
                _audit(
                    "rate_limited",
                    bucket=bucket_key.split(":", 1)[0],
                    org_id=(bucket_key.split(":", 1)[1] if bucket_key.startswith("org:") else ""),
                    path=request.url.path,
                )

        if rate_limited:
            response: Response = JSONResponse(
                status_code=429,
                content={"detail": "Rate limit exceeded"},
                headers={"Retry-After": "60"},
            )
        else:
            payload_too_large = False
            raw_content_length = request.headers.get("content-length")
            if raw_content_length is not None:
                try:
                    content_length = int(raw_content_length)
                except ValueError:
                    content_length = None
                if content_length is not None and (
                    content_length < 0 or content_length > MAX_REQUEST_BYTES
                ):
                    payload_too_large = True

            if not payload_too_large:
                body = await request.body()
                if len(body) > MAX_REQUEST_BYTES:
                    payload_too_large = True

            if payload_too_large:
                response = JSONResponse(
                    status_code=413,
                    content={"detail": "Request payload exceeds 2MB limit"},
                )
            else:
                response = await call_next(request)

        with metrics_lock:
            total_requests += 1
            if response.status_code >= 400:
                error_requests += 1
            if rate_limited:
                rate_limited_requests += 1
        duration_ms = round((time.perf_counter() - start) * 1000.0, 2)
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Process-Time-Ms"] = f"{duration_ms:.2f}"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        logger.info(
            json.dumps(
                {
                    "method": request.method,
                    "path": request.url.path,
                    "status_code": response.status_code,
                    "duration_ms": duration_ms,
                    "request_id": request_id,
                }
            )
        )
        return response

    @fastapi_app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @fastapi_app.get("/readyz")
    def readyz() -> dict[str, Any]:
        if org_registry is not None:
            try:
                org_registry.verify()
            except OrgRegistryError as exc:
                logger.warning("readyz: org store probe failed: %s", exc)
                raise HTTPException(status_code=503, detail="org_store_unreadable") from exc
        return {"status": "ready", "cached_repos": cache.size}

    @fastapi_app.get("/v1/whoami")
    def whoami(
        authorization: str = Header(default="", alias="Authorization"),
        x_attestline_token: str = Header(default="", alias="X-Attestline-Token"),
    ) -> dict[str, Any]:
        org_id = _require_auth(api_token, authorization, x_attestline_token, org_registry)
        if org_id is not None:
            presented = _presented_token(authorization, x_attestline_token)
            if presented.startswith(f"{SESSION_PREFIX}_"):
                session = verify_session(sso_config, presented) if sso_config is not None else None
                return {
                    "authenticated": True,
                    "auth": "sso",
                    "org_id": org_id,
                    "role": "member",
                    "subject": session.login if session else None,
                    "expires_at": session.expires_at if session else None,
                }
            role = "member"
            if org_registry is not None:
                role = _presented_key_role(
                    org_registry,
                    presented,
                    org_id,
                )
            return {
                "authenticated": True,
                "auth": "org-key",
                "org_id": org_id,
                "role": role,
                "expires_at": None,
            }
        resolved_admin = (
            api_token if api_token is not None else os.environ.get("ATTESTLINE_API_TOKEN", "")
        )
        if resolved_admin or org_registry is not None:
            return {
                "authenticated": True,
                "auth": "admin",
                "org_id": None,
                "role": None,
                "expires_at": None,
            }
        return {
            "authenticated": False,
            "auth": "open",
            "org_id": None,
            "role": None,
            "expires_at": None,
        }

    @fastapi_app.get("/metrics", response_class=PlainTextResponse)
    def metrics(
        authorization: str = Header(default="", alias="Authorization"),
        x_attestline_token: str = Header(default="", alias="X-Attestline-Token"),
    ) -> PlainTextResponse:
        _require_admin(api_token, authorization, x_attestline_token, org_registry)
        with metrics_lock:
            current_total_requests = total_requests
            current_error_requests = error_requests
            rate_limited_count = rate_limited_requests
            dup_count = webhook_duplicate_deliveries
        cache_hits = int(getattr(cache, "hits", 0))
        cache_misses = int(getattr(cache, "misses", 0))
        lines = [
            "# HELP attestline_http_requests_total Total HTTP requests processed.",
            "# TYPE attestline_http_requests_total counter",
            f"attestline_http_requests_total {current_total_requests}",
            "# HELP attestline_http_errors_total Total HTTP error responses (status >= 400).",
            "# TYPE attestline_http_errors_total counter",
            f"attestline_http_errors_total {current_error_requests}",
            "# HELP attestline_rate_limited_total Total HTTP requests rejected by rate limiting (429).",
            "# TYPE attestline_rate_limited_total counter",
            f"attestline_rate_limited_total {rate_limited_count}",
            "# HELP attestline_webhook_duplicates_total Total duplicate webhook deliveries skipped.",
            "# TYPE attestline_webhook_duplicates_total counter",
            f"attestline_webhook_duplicates_total {dup_count}",
            "# HELP attestline_repo_cache_entries Number of cached repository maps.",
            "# TYPE attestline_repo_cache_entries gauge",
            f"attestline_repo_cache_entries {cache.size}",
            "# HELP attestline_repo_cache_hits_total Total repository index cache hits.",
            "# TYPE attestline_repo_cache_hits_total counter",
            f"attestline_repo_cache_hits_total {cache_hits}",
            "# HELP attestline_repo_cache_misses_total Total repository index cache misses.",
            "# TYPE attestline_repo_cache_misses_total counter",
            f"attestline_repo_cache_misses_total {cache_misses}",
        ]
        return PlainTextResponse(
            content="\n".join(lines) + "\n",
            media_type="text/plain; version=0.0.4; charset=utf-8",
        )

    @fastapi_app.post("/v1/cache/clear")
    def clear_cache(
        authorization: str = Header(default="", alias="Authorization"),
        x_attestline_token: str = Header(default="", alias="X-Attestline-Token"),
    ) -> dict[str, Any]:
        _require_admin(api_token, authorization, x_attestline_token, org_registry)
        cleared = cache.size
        cache.clear()
        return {"status": "cleared", "cleared_entries": cleared}

    @fastapi_app.post("/v1/index", response_model=RepoMap)
    def index_endpoint(
        body: IndexRequest,
        authorization: str = Header(default="", alias="Authorization"),
        x_attestline_token: str = Header(default="", alias="X-Attestline-Token"),
    ) -> RepoMap:
        org_id = _require_auth(api_token, authorization, x_attestline_token, org_registry)
        repo_path = _resolve_allowed_repo_root(
            body.repo_root, allowed_workspace_root, org_id, org_registry
        )
        return cache.get_or_index(repo_path, scope=org_id or "")

    @fastapi_app.get("/v1/repo/file")
    def repo_file_endpoint(
        repo_root: str = ".",
        path: str = "",
        authorization: str = Header(default="", alias="Authorization"),
        x_attestline_token: str = Header(default="", alias="X-Attestline-Token"),
    ) -> dict[str, Any]:
        """Read a text file inside an authorized repo root (evidence viewer)."""
        org_id = _require_auth(api_token, authorization, x_attestline_token, org_registry)
        repo_path = _resolve_allowed_repo_root(
            repo_root, allowed_workspace_root, org_id, org_registry
        )
        if not path:
            raise HTTPException(status_code=422, detail="path is required")
        target = (repo_path / path).resolve()
        if not target.is_relative_to(repo_path) or target == repo_path:
            raise HTTPException(status_code=422, detail="path escapes the repository root")
        if not target.is_file():
            raise HTTPException(status_code=404, detail="file not found")
        if target.stat().st_size > MAX_REPO_FILE_BYTES:
            raise HTTPException(status_code=413, detail="file exceeds the 256KB read limit")
        try:
            content = target.read_text(encoding="utf-8")
        except UnicodeDecodeError as exc:
            raise HTTPException(status_code=415, detail="file is not valid UTF-8 text") from exc
        return {
            "path": str(target.relative_to(repo_path)),
            "repo_root": str(repo_path),
            "content": content,
        }

    @fastapi_app.get("/v1/plugin/inspect")
    def plugin_inspect_endpoint(
        repo_root: str = ".",
        authorization: str = Header(default="", alias="Authorization"),
        x_attestline_token: str = Header(default="", alias="X-Attestline-Token"),
    ) -> dict[str, Any]:
        """Inspect .cursor-plugin/.claude-plugin manifests and components."""
        org_id = _require_auth(api_token, authorization, x_attestline_token, org_registry)
        repo_path = _resolve_allowed_repo_root(
            repo_root, allowed_workspace_root, org_id, org_registry
        )
        return inspect_plugins(repo_path).model_dump()

    @fastapi_app.get("/v1/mcp/tools")
    def mcp_tools_endpoint(
        authorization: str = Header(default="", alias="Authorization"),
        x_attestline_token: str = Header(default="", alias="X-Attestline-Token"),
    ) -> dict[str, Any]:
        """Return the MCP server's advertised tool catalog."""
        _require_auth(api_token, authorization, x_attestline_token, org_registry)
        tools = list_mcp_tool_definitions()
        return {
            "count": len(tools),
            "tools": [
                {
                    "name": str(tool.get("name", "")),
                    "description": str(tool.get("description", "")),
                }
                for tool in tools
            ],
        }

    @fastapi_app.post("/v1/drift/audit")
    def drift_audit(
        body: DriftAuditRequest,
        authorization: str = Header(default="", alias="Authorization"),
        x_attestline_token: str = Header(default="", alias="X-Attestline-Token"),
    ) -> DriftReport:
        org_id = _require_auth(api_token, authorization, x_attestline_token, org_registry)
        repo_path = _resolve_allowed_repo_root(
            body.repo_root, allowed_workspace_root, org_id, org_registry
        )
        repo_map = cache.get_or_index(repo_path, scope=org_id or "")
        report = check_spec_drift(
            body.prd_markdown,
            repo_map,
            prd_path=body.prd_path,
            repo_root=repo_path,
        )
        # Persist a compact run summary for /v1/audit-runs. History is
        # best-effort: a store failure must never fail the audit itself.
        if resolved_run_history_store is not None:
            try:
                resolved_run_history_store.append(
                    record_from_drift_report(
                        report,
                        org_id=org_id or "",
                        repo_root=str(repo_path),
                        prd_path=body.prd_path,
                    )
                )
            except OSError:
                logger.warning("run history append failed", exc_info=True)
        return report

    @fastapi_app.post("/v1/risk/predict", response_model=RiskPrediction)
    def risk_predict_endpoint(
        body: DriftAuditRequest,
        authorization: str = Header(default="", alias="Authorization"),
        x_attestline_token: str = Header(default="", alias="X-Attestline-Token"),
    ) -> RiskPrediction:
        """Evidence-backed delivery-risk score calibrated on run history."""
        org_id = _require_auth(api_token, authorization, x_attestline_token, org_registry)
        repo_path = _resolve_allowed_repo_root(
            body.repo_root, allowed_workspace_root, org_id, org_registry
        )
        repo_map = cache.get_or_index(repo_path, scope=org_id or "")
        report = check_spec_drift(
            body.prd_markdown,
            repo_map,
            prd_path=body.prd_path,
            repo_root=repo_path,
        )
        history: list[AuditRunRecord] = []
        if resolved_run_history_store is not None:
            history = resolved_run_history_store.query(org_id=org_id or "")
        return predict_risk(
            report,
            repo_root=str(repo_path),
            prd_path=body.prd_path,
            history=history,
        )

    @fastapi_app.post("/v1/schedule/plan", response_model=SchedulePlan)
    def schedule_plan_endpoint(
        body: DriftAuditRequest,
        authorization: str = Header(default="", alias="Authorization"),
        x_attestline_token: str = Header(default="", alias="X-Attestline-Token"),
    ) -> SchedulePlan:
        """Critical-path schedule over spec requirements (unit durations)."""
        org_id = _require_auth(api_token, authorization, x_attestline_token, org_registry)
        _resolve_allowed_repo_root(body.repo_root, allowed_workspace_root, org_id, org_registry)
        return compute_schedule(body.prd_markdown)

    @fastapi_app.post("/v1/verify/progress", response_model=ProgressReport)
    def verify_progress_endpoint(
        body: ProgressVerifyRequest,
        authorization: str = Header(default="", alias="Authorization"),
        x_attestline_token: str = Header(default="", alias="X-Attestline-Token"),
    ) -> ProgressReport:
        """Reported vs demonstrable progress: completion claims in the spec
        and requirement/roadmap artifacts, each checked against the index."""
        org_id = _require_auth(api_token, authorization, x_attestline_token, org_registry)
        repo_path = _resolve_allowed_repo_root(
            body.repo_root, allowed_workspace_root, org_id, org_registry
        )
        repo_map = cache.get_or_index(repo_path, scope=org_id or "")
        artifacts: list[Artifact] = []
        if org_id:
            try:
                artifacts = _require_artifact_store().list_artifacts(org_id)
            except (ArtifactStoreError, HTTPException):
                logger.warning("artifact store unavailable for progress verify")
        return verify_progress(
            body.prd_markdown,
            repo_map,
            artifacts=artifacts,
            repo_root=str(repo_path),
            prd_path=body.prd_path,
        )

    @fastapi_app.post("/v1/execution-graph", response_model=ExecutionGraph)
    def execution_graph_endpoint(
        body: ExecutionGraphRequest,
        authorization: str = Header(default="", alias="Authorization"),
        x_attestline_token: str = Header(default="", alias="X-Attestline-Token"),
    ) -> ExecutionGraph:
        """Execution graph: spec requirements ↔ contracts ↔ artifacts ↔
        drift findings, every edge traceable to a deterministic rule."""
        org_id = _require_auth(api_token, authorization, x_attestline_token, org_registry)
        repo_path = _resolve_allowed_repo_root(
            body.repo_root, allowed_workspace_root, org_id, org_registry
        )
        repo_map = cache.get_or_index(repo_path, scope=org_id or "")
        artifacts: list[Artifact] = []
        if org_id:
            try:
                artifacts = _require_artifact_store().list_artifacts(org_id)
            except (ArtifactStoreError, HTTPException):
                logger.warning("artifact store unavailable for execution graph")
        drift_report = (
            check_spec_drift(
                body.prd_markdown,
                repo_map,
                prd_path=body.prd_path,
                repo_root=repo_path,
            )
            if body.prd_markdown.strip()
            else None
        )
        return build_execution_graph(
            body.prd_markdown,
            repo_map,
            artifacts=artifacts,
            drift_report=drift_report,
            repo_root=str(repo_path),
            prd_path=body.prd_path,
        )

    @fastapi_app.post("/v1/fix-prd", response_model=FixPrdResult)
    def fix_prd_endpoint(
        body: FixPrdRequest,
        authorization: str = Header(default="", alias="Authorization"),
        x_attestline_token: str = Header(default="", alias="X-Attestline-Token"),
    ) -> FixPrdResult:
        org_id = _require_auth(api_token, authorization, x_attestline_token, org_registry)
        repo_path = _resolve_allowed_repo_root(
            body.repo_root, allowed_workspace_root, org_id, org_registry
        )
        repo_map = cache.get_or_index(repo_path, scope=org_id or "")
        result = fix_prd_markdown(
            body.prd_markdown,
            repo_map,
            prd_path=body.prd_path,
            repo_root=repo_path,
        )
        if not body.apply:
            return result
        if result.updated_markdown == body.prd_markdown:
            return result.model_copy(update={"applied": True})
        # Apply writes the spec file — the resolved path must stay
        # inside the authorized repo root (no traversal writes).
        target = (repo_path / body.prd_path).resolve()
        if not target.is_relative_to(repo_path) or target == repo_path:
            raise HTTPException(
                status_code=422,
                detail="prd_path escapes the repository root",
            )
        target.write_text(result.updated_markdown, encoding="utf-8")
        _audit(
            "prd_repaired",
            org_id=org_id,
            prd_path=body.prd_path,
            repo_root=str(repo_path),
            fixed_citations=result.fixed_citations_count,
            fixed_types=result.fixed_types_count,
        )
        return result.model_copy(update={"applied": True})

    @fastapi_app.post("/v1/federate", response_model=FederateResponse)
    def federate_endpoint(
        body: FederateRequest,
        authorization: str = Header(default="", alias="Authorization"),
        x_attestline_token: str = Header(default="", alias="X-Attestline-Token"),
    ) -> FederateResponse:
        org_id = _require_auth(api_token, authorization, x_attestline_token, org_registry)
        # Every repo root passes the same tenancy boundary as /v1/index —
        # a single out-of-scope root rejects the whole federation rather
        # than silently dropping a tenant's repo.
        named: list[tuple[str, RepoMap]] = []
        for alias, raw_root in body.repos.items():
            repo_path = _resolve_allowed_repo_root(
                raw_root, allowed_workspace_root, org_id, org_registry
            )
            named.append((alias, cache.get_or_index(repo_path, scope=org_id or "")))
        federated = merge_repo_maps(named)
        _audit(
            "repos_federated",
            org_id=org_id,
            aliases=sorted(body.repos),
            models=len(federated.models),
            routes=len(federated.routes),
        )
        drift = None
        if body.prd_markdown is not None:
            drift = check_spec_drift(
                body.prd_markdown,
                federated,
                prd_path=body.prd_path,
            )
        return FederateResponse(repo_map=federated, drift_report=drift)

    @fastapi_app.post("/v1/summarize", response_model=PMDriftSummary)
    def summarize_endpoint(
        body: SummarizeRequest,
        authorization: str = Header(default="", alias="Authorization"),
        x_attestline_token: str = Header(default="", alias="X-Attestline-Token"),
    ) -> PMDriftSummary:
        org_id = _require_auth(api_token, authorization, x_attestline_token, org_registry)
        repo_path = _resolve_allowed_repo_root(
            body.repo_root, allowed_workspace_root, org_id, org_registry
        )
        repo_map = cache.get_or_index(repo_path, scope=org_id or "")
        report = check_spec_drift(
            body.prd_markdown,
            repo_map,
            prd_path=body.prd_path,
            repo_root=repo_path,
        )
        client = None if body.offline else effective_llm_client
        return summarize_drift_report(report, llm_client=client)

    @fastapi_app.post("/v1/semantic-audit", response_model=SemanticDriftReport)
    def semantic_audit(
        body: SemanticAuditRequest,
        authorization: str = Header(default="", alias="Authorization"),
        x_attestline_token: str = Header(default="", alias="X-Attestline-Token"),
    ) -> SemanticDriftReport:
        org_id = _require_auth(api_token, authorization, x_attestline_token, org_registry)
        repo_path = _resolve_allowed_repo_root(
            body.repo_root, allowed_workspace_root, org_id, org_registry
        )
        repo_map = cache.get_or_index(repo_path, scope=org_id or "")
        client = None if body.offline else effective_llm_client
        return audit_semantic_drift(
            body.prd_markdown,
            repo_map,
            prd_path=body.prd_path,
            repo_root=repo_path,
            llm_client=client,
            embedder=effective_embedder,
        )

    @fastapi_app.post("/v1/tickets/audit", response_model=TicketSyncReport)
    def tickets_audit(
        body: TicketAuditRequest,
        authorization: str = Header(default="", alias="Authorization"),
        x_attestline_token: str = Header(default="", alias="X-Attestline-Token"),
    ) -> TicketSyncReport:
        org_id = _require_auth(api_token, authorization, x_attestline_token, org_registry)
        repo_path = _resolve_allowed_repo_root(
            body.repo_root, allowed_workspace_root, org_id, org_registry
        )
        repo_map = cache.get_or_index(repo_path, scope=org_id or "")
        return audit_ticket_against_repo(
            body.ticket_id,
            body.title,
            body.description,
            repo_map,
            provider=body.provider,
            repo_root=repo_path,
        )

    @fastapi_app.post("/v1/checklist", response_model=EdgeCaseChecklist)
    def checklist_endpoint(
        body: ChecklistRequest,
        authorization: str = Header(default="", alias="Authorization"),
        x_attestline_token: str = Header(default="", alias="X-Attestline-Token"),
    ) -> EdgeCaseChecklist:
        org_id = _require_auth(api_token, authorization, x_attestline_token, org_registry)
        repo_path = _resolve_allowed_repo_root(
            body.repo_root, allowed_workspace_root, org_id, org_registry
        )
        repo_map = cache.get_or_index(repo_path, scope=org_id or "")
        return generate_edge_case_checklist(
            repo_map,
            prd_markdown=body.prd_markdown,
            repo_root=repo_path,
        )

    @fastapi_app.post("/v1/canvas", response_class=HTMLResponse)
    def canvas_endpoint(
        body: CanvasRequest,
        authorization: str = Header(default="", alias="Authorization"),
        x_attestline_token: str = Header(default="", alias="X-Attestline-Token"),
    ) -> HTMLResponse:
        org_id = _require_auth(api_token, authorization, x_attestline_token, org_registry)
        repo_path = _resolve_allowed_repo_root(
            body.repo_root, allowed_workspace_root, org_id, org_registry
        )
        repo_map = cache.get_or_index(repo_path, scope=org_id or "")
        report = check_spec_drift(
            body.prd_markdown,
            repo_map,
            prd_path=body.prd_path,
            repo_root=repo_path,
        )
        html_doc = render_split_pane_canvas(body.prd_markdown, repo_map, report)
        return HTMLResponse(content=html_doc)

    @fastapi_app.post("/v1/release-notes", response_model=ReleaseNotesReport)
    def release_notes_endpoint(
        body: ReleaseNotesRequest,
        authorization: str = Header(default="", alias="Authorization"),
        x_attestline_token: str = Header(default="", alias="X-Attestline-Token"),
    ) -> ReleaseNotesReport:
        org_id = _require_auth(api_token, authorization, x_attestline_token, org_registry)
        repo_path = _resolve_allowed_repo_root(
            body.repo_root, allowed_workspace_root, org_id, org_registry
        )
        repo_map = cache.get_or_index(repo_path, scope=org_id or "")
        return generate_release_notes_and_coverage(
            body.prd_markdown,
            body.diff_text,
            repo_map,
            prd_path=body.prd_path,
            version=body.version,
            repo_root=repo_path,
        )

    @fastapi_app.post("/v1/scope-coverage", response_model=ScopeCoverageDetail)
    def scope_coverage_endpoint(
        body: ScopeCoverageRequest,
        authorization: str = Header(default="", alias="Authorization"),
        x_attestline_token: str = Header(default="", alias="X-Attestline-Token"),
    ) -> ScopeCoverageDetail:
        org_id = _require_auth(api_token, authorization, x_attestline_token, org_registry)
        repo_path = _resolve_allowed_repo_root(
            body.repo_root, allowed_workspace_root, org_id, org_registry
        )
        repo_map = cache.get_or_index(repo_path, scope=org_id or "")
        return compute_scope_coverage_detail(body.prd_markdown, repo_map)

    @fastapi_app.post("/v1/agent/run", response_model=AgentRunResult)
    def agent_run_endpoint(
        body: AgentRunRequest,
        authorization: str = Header(default="", alias="Authorization"),
        x_attestline_token: str = Header(default="", alias="X-Attestline-Token"),
    ) -> AgentRunResult:
        org_id = _require_auth(api_token, authorization, x_attestline_token, org_registry)
        repo_path = _resolve_allowed_repo_root(
            body.repo_root, allowed_workspace_root, org_id, org_registry
        )
        repo_map = cache.get_or_index(repo_path, scope=org_id or "")
        client = None if body.offline else effective_llm_client
        result = run_workflow(
            body.workflow,
            repo_map=repo_map,
            prd_markdown=body.prd_markdown,
            prd_path=body.prd_path,
            repo_root=repo_path,
            llm_client=client,
        )
        failed = [st.id for st in result.steps if st.status == "failed"]
        _audit(
            "agent_workflow_run",
            org_id=org_id,
            workflow=body.workflow,
            steps=len(result.steps),
            failed_steps=len(failed),
            failed_step_ids=",".join(failed),
            verdict=result.ship_recommendation,
        )
        return result

    @fastapi_app.post("/v1/flags/audit", response_model=FlagAuditReport)
    def flags_audit_endpoint(
        payload: FlagAuditRequest,
        authorization: str = Header(default="", alias="Authorization"),
        x_attestline_token: str = Header(default="", alias="X-Attestline-Token"),
    ) -> FlagAuditReport:
        org_id = _require_auth(api_token, authorization, x_attestline_token, org_registry)
        repo_path = _resolve_allowed_repo_root(
            payload.repo_root, allowed_workspace_root, org_id, org_registry
        )
        return audit_feature_flags_and_rollout(payload.prd_markdown, repo_path)

    @fastapi_app.post("/v1/telemetry/verify", response_model=TelemetryVerificationReport)
    def telemetry_verify_endpoint(
        body: TelemetryVerifyRequest,
        authorization: str = Header(default="", alias="Authorization"),
        x_attestline_token: str = Header(default="", alias="X-Attestline-Token"),
    ) -> TelemetryVerificationReport:
        org_id = _require_auth(api_token, authorization, x_attestline_token, org_registry)
        if (body.events is None) == (body.source is None):
            raise HTTPException(
                status_code=422,
                detail="Provide exactly one of 'events' or 'source'.",
            )
        repo_path = _resolve_allowed_repo_root(
            body.repo_root, allowed_workspace_root, org_id, org_registry
        )
        repo_map = cache.get_or_index(repo_path, scope=org_id or "")
        if body.source is not None:
            try:
                fetched = fetch_telemetry_events(body.source, limit=body.limit)
            except ConnectorFetchError as exc:
                raise HTTPException(status_code=502, detail=str(exc)) from exc
            return verify_telemetry_samples(repo_map, [e.model_dump() for e in fetched.events])
        return verify_telemetry_samples(repo_map, body.events or [])

    @fastapi_app.post("/v1/telemetry/audit", response_model=TelemetryAuditReport)
    def telemetry_audit_endpoint(
        payload: TelemetryAuditRequest,
        authorization: str = Header(default="", alias="Authorization"),
        x_attestline_token: str = Header(default="", alias="X-Attestline-Token"),
    ) -> TelemetryAuditReport:
        org_id = _require_auth(api_token, authorization, x_attestline_token, org_registry)
        repo_path = _resolve_allowed_repo_root(
            payload.repo_root, allowed_workspace_root, org_id, org_registry
        )
        repo_map = cache.get_or_index(repo_path, scope=org_id or "")
        return audit_telemetry_alignment(payload.prd_markdown, repo_map)

    @fastapi_app.get("/v1/github-app/manifest")
    def github_app_manifest_endpoint(
        name: str = "attestline-drift",
        webhook_url: str = "",
        redirect_url: str | None = None,
        homepage_url: str = "https://github.com/creova-gif/attestline",
        authorization: str = Header(default="", alias="Authorization"),
        x_attestline_token: str = Header(default="", alias="X-Attestline-Token"),
    ) -> dict[str, Any]:
        _require_admin(api_token, authorization, x_attestline_token, org_registry)
        if not webhook_url.strip():
            raise HTTPException(status_code=422, detail="webhook_url is required")
        try:
            return build_app_manifest(
                name=name,
                webhook_url=webhook_url,
                redirect_url=redirect_url,
                homepage_url=homepage_url,
            )
        except (GitHubAppError, ValueError) as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @fastapi_app.post(
        "/v1/github-app/manifest/conversions",
        response_model=GitHubAppCredentials,
    )
    def github_app_manifest_conversion_endpoint(
        body: GitHubManifestConversionRequest,
        authorization: str = Header(default="", alias="Authorization"),
        x_attestline_token: str = Header(default="", alias="X-Attestline-Token"),
    ) -> GitHubAppCredentials:
        _require_admin(api_token, authorization, x_attestline_token, org_registry)
        try:
            return exchange_manifest_code(body.code)
        except GitHubAppError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    @fastapi_app.post(
        "/v1/github-app/installations/{installation_id}/token",
        response_model=GitHubInstallationToken,
    )
    def github_app_installation_token_endpoint(
        installation_id: int,
        authorization: str = Header(default="", alias="Authorization"),
        x_attestline_token: str = Header(default="", alias="X-Attestline-Token"),
    ) -> GitHubInstallationToken:
        _require_admin(api_token, authorization, x_attestline_token, org_registry)
        if effective_github_app is None:
            raise HTTPException(
                status_code=503,
                detail=(
                    "GitHub App is not configured. Set ATTESTLINE_GITHUB_APP_ID "
                    "and ATTESTLINE_GITHUB_APP_PRIVATE_KEY."
                ),
            )
        try:
            return effective_github_app.installation_token(installation_id)
        except GitHubAppError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    @fastapi_app.get("/v1/audit-log", response_model=AuditLogResponse)
    def audit_log_endpoint(
        event: str | None = None,
        org_id: str | None = None,
        since: str | None = None,
        limit: int = 100,
        authorization: str = Header(default="", alias="Authorization"),
        x_attestline_token: str = Header(default="", alias="X-Attestline-Token"),
    ) -> AuditLogResponse:
        caller_org = _require_auth(api_token, authorization, x_attestline_token, org_registry)
        if resolved_audit_store is None:
            return AuditLogResponse(configured=False, events=[])
        # Tenant callers are scoped to their own org's events; the admin token
        # (or auth-disabled dev mode) may filter on any org.
        scoped_org = caller_org if caller_org is not None else org_id
        try:
            events = resolved_audit_store.query(
                org_id=scoped_org if scoped_org else None,
                event=event or None,
                since=since or None,
                limit=max(1, min(limit, 500)),
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        # Reading the security log is itself an auditable event.
        _audit("audit_log_read", org_id=caller_org or "")
        return AuditLogResponse(configured=True, events=events)

    @fastapi_app.put("/v1/benchmark/opt-in", response_model=BenchmarkOptIn)
    def benchmark_opt_in_endpoint(
        body: BenchmarkOptInRequest,
        authorization: str = Header(default="", alias="Authorization"),
        x_attestline_token: str = Header(default="", alias="X-Attestline-Token"),
    ) -> BenchmarkOptIn:
        """Consent toggle for benchmark cohort participation (org-admin)."""
        resolved = _artifact_auth(authorization, x_attestline_token)
        org = _artifact_org(resolved, body.org_id or None)
        if org == DEFAULT_ORG_ID and resolved is None:
            raise HTTPException(
                status_code=400,
                detail="benchmark opt-in requires an org credential",
            )
        _require_org_admin(org, api_token, authorization, x_attestline_token, org_registry)
        store = _require_artifact_store()
        result = set_benchmark_opt_in(store, org, opted_in=body.opted_in, actor=resolved or "admin")
        _audit(
            "benchmark_opt_in_changed",
            org_id=org,
            opted_in=body.opted_in,
        )
        return result

    @fastapi_app.get("/v1/benchmarks", response_model=BenchmarkReport)
    def benchmarks_endpoint(
        authorization: str = Header(default="", alias="Authorization"),
        x_attestline_token: str = Header(default="", alias="X-Attestline-Token"),
    ) -> BenchmarkReport:
        """k-anonymized, DP-noised cohort benchmarks (opt-in orgs only)."""
        resolved = _artifact_auth(authorization, x_attestline_token)
        if org_registry is None or resolved_run_history_store is None:
            return BenchmarkReport(
                configured=False,
                opted_in_orgs=0,
                contributing_orgs=0,
                min_cohort=0,
                released=False,
                reason="org registry or run history is not configured",
                epsilon=0.0,
            )
        store = _require_artifact_store()
        report = benchmark_report(org_registry, store, resolved_run_history_store)
        caller_org = _artifact_org(resolved, None)
        report.caller_opted_in = benchmark_opt_in(store, caller_org)
        return report

    def _bench_repo_context(
        body: AgentBenchRunRequest,
        org_id: str | None,
    ) -> tuple[Path, RepoMap]:
        repo_path = _resolve_allowed_repo_root(
            body.repo_root, allowed_workspace_root, org_id, org_registry
        )
        repo_map = cache.get_or_index(repo_path, scope=org_id or "")
        return repo_path, repo_map

    def _bench_truth(
        body: AgentBenchRunRequest,
        repo_path: Path,
        repo_map: RepoMap,
    ) -> dict[str, Any]:
        if get_bench_task(body.task_id) is None:
            raise HTTPException(status_code=404, detail="unknown benchmark task")
        return compute_ground_truth(
            body.task_id,
            repo_map=repo_map,
            repo_root=repo_path,
            prd_markdown=body.prd_markdown,
            prd_path=body.prd_path,
            ticket_id=body.ticket_id,
            ticket_title=body.ticket_title,
            ticket_description=body.ticket_description,
            provider=body.provider,
            diff_text=body.diff_text,
            telemetry_events=body.telemetry_events,
        )

    @fastapi_app.get("/v1/bench/agents/tasks", response_model=list[AgentBenchTaskInfo])
    def agent_bench_tasks_endpoint(
        authorization: str = Header(default="", alias="Authorization"),
        x_attestline_token: str = Header(default="", alias="X-Attestline-Token"),
    ) -> list[AgentBenchTaskInfo]:
        """Benchmark task catalog — prompts, required tools, call budgets."""
        _require_auth(api_token, authorization, x_attestline_token, org_registry)
        return bench_task_catalog()

    @fastapi_app.post("/v1/bench/agents/reference", response_model=AgentTranscript)
    def agent_bench_reference_endpoint(
        body: AgentBenchRunRequest,
        authorization: str = Header(default="", alias="Authorization"),
        x_attestline_token: str = Header(default="", alias="X-Attestline-Token"),
    ) -> AgentTranscript:
        """Run the oracle reference agent on a task; returns its transcript."""
        org_id = _require_auth(api_token, authorization, x_attestline_token, org_registry)
        repo_path, _repo_map = _bench_repo_context(body, org_id)
        if get_bench_task(body.task_id) is None:
            raise HTTPException(status_code=404, detail="unknown benchmark task")
        transcript = run_reference_agent(
            body.task_id,
            repo_root=repo_path,
            prd_markdown=body.prd_markdown,
            prd_path=body.prd_path,
            ticket_id=body.ticket_id,
            ticket_title=body.ticket_title,
            ticket_description=body.ticket_description,
            provider=body.provider,
            diff_text=body.diff_text,
            telemetry_events=body.telemetry_events,
        )
        _audit(
            "agent_bench_reference_run",
            org_id=org_id,
            task_id=body.task_id,
            calls=len(transcript.calls),
        )
        return transcript

    @fastapi_app.post("/v1/bench/agents/score", response_model=AgentBenchReport)
    def agent_bench_score_endpoint(
        body: AgentBenchScoreRequest,
        authorization: str = Header(default="", alias="Authorization"),
        x_attestline_token: str = Header(default="", alias="X-Attestline-Token"),
    ) -> AgentBenchReport:
        """Score recorded agent transcripts against recomputed ground truth."""
        org_id = _require_auth(api_token, authorization, x_attestline_token, org_registry)
        repo_path, repo_map = _bench_repo_context(body, org_id)
        truth = _bench_truth(body, repo_path, repo_map)
        report = score_agent_runs(body.task_id, body.transcripts, truth)
        _audit(
            "agent_bench_scored",
            org_id=org_id,
            task_id=body.task_id,
            transcripts=len(body.transcripts),
            scores=json.dumps(
                [s.model_dump() for s in report.scores[:25]],
                separators=(",", ":"),
            ),
        )
        return report

    @fastapi_app.get(
        "/v1/bench/agents/history",
        response_model=AgentBenchHistoryResponse,
    )
    def agent_bench_history_endpoint(
        limit: int = 50,
        authorization: str = Header(default="", alias="Authorization"),
        x_attestline_token: str = Header(default="", alias="X-Attestline-Token"),
    ) -> AgentBenchHistoryResponse:
        """Past agent-benchmark scoring runs for this org (audit-derived)."""
        org_id = _require_auth(api_token, authorization, x_attestline_token, org_registry)
        if resolved_audit_store is None:
            return AgentBenchHistoryResponse(configured=False, entries=[])
        events = resolved_audit_store.query(
            org_id=org_id or None,
            event="agent_bench_scored",
            limit=max(1, min(limit, 200)),
        )
        entries: list[AgentBenchHistoryEntry] = []
        for ev in events:
            try:
                scores = [
                    AgentTaskScore.model_validate(item)
                    for item in json.loads(ev.fields.get("scores", "[]"))
                ]
            except (ValueError, TypeError):
                scores = []
            entries.append(
                AgentBenchHistoryEntry(
                    timestamp=ev.timestamp,
                    task_id=ev.fields.get("task_id", ""),
                    transcript_count=int(ev.fields.get("transcripts", "0") or 0),
                    scores=scores,
                )
            )
        return AgentBenchHistoryResponse(configured=True, entries=entries)

    @fastapi_app.get(
        "/v1/bench/agents/leaderboard",
        response_model=AgentLeaderboardResponse,
    )
    def agent_bench_leaderboard_endpoint(
        limit: int = 200,
        authorization: str = Header(default="", alias="Authorization"),
        x_attestline_token: str = Header(default="", alias="X-Attestline-Token"),
    ) -> AgentLeaderboardResponse:
        """Cross-agent leaderboard aggregated from scoring history.

        Latest score per agent×task wins; rows rank by mean score across
        covered tasks. History-derived — only recorded ``agent_bench_scored``
        events count, nothing is estimated.
        """
        org_id = _require_auth(api_token, authorization, x_attestline_token, org_registry)
        if resolved_audit_store is None:
            return AgentLeaderboardResponse(
                configured=False,
                note="Audit log not configured on this deployment.",
            )
        events = resolved_audit_store.query(
            org_id=org_id or None,
            event="agent_bench_scored",
            limit=max(1, min(limit, 500)),
        )
        entries: list[AgentBenchHistoryEntry] = []
        for ev in events:
            try:
                scores = [
                    AgentTaskScore.model_validate(item)
                    for item in json.loads(ev.fields.get("scores", "[]"))
                ]
            except (ValueError, TypeError):
                scores = []
            entries.append(
                AgentBenchHistoryEntry(
                    timestamp=ev.timestamp,
                    task_id=ev.fields.get("task_id", ""),
                    transcript_count=int(ev.fields.get("transcripts", "0") or 0),
                    scores=scores,
                )
            )
        rows = build_agent_leaderboard(entries)
        return AgentLeaderboardResponse(
            configured=True,
            rows=rows,
            note=(
                "Mean of each agent's latest score per task across recorded "
                "runs; unconfigured audit log yields an empty board."
            ),
        )

    @fastapi_app.post("/v1/feedback/verdicts", response_model=VerdictSubmissionResponse)
    def verdict_submit_endpoint(
        body: VerdictSubmissionRequest,
        authorization: str = Header(default="", alias="Authorization"),
        x_attestline_token: str = Header(default="", alias="X-Attestline-Token"),
    ) -> VerdictSubmissionResponse:
        """Ingest an authorized partner verdict-label export.

        Body is the exact ``verdict --export --format json`` document — the
        schema stamp is verified, the submission is persisted to the org's
        partition of the verdict-collection store, and a histogram+digest
        event lands in the audit log. Nothing is accepted implicitly; the
        partner runs ``verdict --submit`` deliberately.
        """
        org_id = _require_auth(api_token, authorization, x_attestline_token, org_registry)
        if resolved_verdict_store is None:
            raise HTTPException(
                status_code=503,
                detail="verdict collection is not configured on this deployment "
                "(ATTESTLINE_VERDICT_STORE unset)",
            )
        if body.export_schema != EXPORT_SCHEMA:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"unsupported verdict export schema {body.export_schema!r} "
                    f"(expected {EXPORT_SCHEMA!r})"
                ),
            )
        verdict_hist: dict[str, int] = {}
        category_hist: dict[str, int] = {}
        for label in body.labels:
            verdict_hist[label.verdict.value] = verdict_hist.get(label.verdict.value, 0) + 1
            if label.exception_category is not None:
                key = label.exception_category.value
                category_hist[key] = category_hist.get(key, 0) + 1
        received_at = datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")
        digest = hashlib.sha256(
            json.dumps(
                [label.model_dump(mode="json") for label in body.labels],
                sort_keys=True,
                separators=(",", ":"),
            ).encode("utf-8")
        ).hexdigest()[:16]
        resolved_verdict_store.append(
            VerdictSubmissionRecord(
                org_id=org_id or "default",
                submitted_at=received_at,
                exported_at=body.exported_at,
                labels=body.labels,
            )
        )
        _audit(
            "verdict_export_submitted",
            org_id=org_id or "",
            accepted=len(body.labels),
            exported_at=body.exported_at,
            verdicts=json.dumps(verdict_hist, sort_keys=True, separators=(",", ":")),
            categories=json.dumps(category_hist, sort_keys=True, separators=(",", ":")),
            digest=digest,
        )
        return VerdictSubmissionResponse(
            accepted=len(body.labels),
            org_id=org_id or "default",
            received_at=received_at,
        )

    @fastapi_app.get(
        "/v1/feedback/verdicts",
        response_model=VerdictSubmissionHistoryResponse,
    )
    def verdict_submissions_endpoint(
        limit: int = 50,
        authorization: str = Header(default="", alias="Authorization"),
        x_attestline_token: str = Header(default="", alias="X-Attestline-Token"),
    ) -> VerdictSubmissionHistoryResponse:
        """Past verdict-label submissions for this org.

        Lets the submitting partner verify exactly what was shared — the
        transparency half of the opt-in contract.
        """
        org_id = _require_auth(api_token, authorization, x_attestline_token, org_registry)
        if resolved_verdict_store is None:
            return VerdictSubmissionHistoryResponse(configured=False, entries=[])
        records = resolved_verdict_store.submissions(
            org_id=org_id or "default",
            limit=max(1, min(limit, 200)),
        )
        entries: list[VerdictSubmissionEntry] = []
        for record in records:
            verdicts: dict[str, int] = {}
            categories: dict[str, int] = {}
            for label in record.labels:
                verdicts[label.verdict.value] = verdicts.get(label.verdict.value, 0) + 1
                if label.exception_category is not None:
                    key = label.exception_category.value
                    categories[key] = categories.get(key, 0) + 1
            entries.append(
                VerdictSubmissionEntry(
                    timestamp=record.submitted_at,
                    accepted=len(record.labels),
                    exported_at=record.exported_at,
                    verdicts=verdicts,
                    categories=categories,
                    labels=record.labels,
                )
            )
        return VerdictSubmissionHistoryResponse(configured=True, entries=entries)

    @fastapi_app.put("/v1/comms/opt-in", response_model=CommsOptIn)
    def comms_opt_in_endpoint(
        body: CommsOptInRequest,
        authorization: str = Header(default="", alias="Authorization"),
        x_attestline_token: str = Header(default="", alias="X-Attestline-Token"),
    ) -> CommsOptIn:
        """Consent toggle for comms (Slack/Notion) ingestion — org-admin."""
        resolved = _artifact_auth(authorization, x_attestline_token)
        org = _artifact_org(resolved, body.org_id or None)
        if org == DEFAULT_ORG_ID and resolved is None:
            raise HTTPException(
                status_code=400,
                detail="comms opt-in requires an org credential",
            )
        _require_org_admin(org, api_token, authorization, x_attestline_token, org_registry)
        store = _require_artifact_store()
        result = set_comms_opt_in(store, org, opted_in=body.opted_in, actor=resolved or "admin")
        _audit(
            "comms_opt_in_changed",
            org_id=org,
            opted_in=body.opted_in,
        )
        return result

    @fastapi_app.get("/v1/comms/events", response_model=CommsEventsResponse)
    def comms_events_endpoint(
        provider: str | None = None,
        org_id: str | None = None,
        limit: int = 50,
        authorization: str = Header(default="", alias="Authorization"),
        x_attestline_token: str = Header(default="", alias="X-Attestline-Token"),
    ) -> CommsEventsResponse:
        """List stored comms-ingestion events for the caller's org."""
        resolved = _artifact_auth(authorization, x_attestline_token)
        store = _require_artifact_store()
        org = _artifact_org(resolved, org_id)
        return CommsEventsResponse(
            configured=True,
            opted_in=comms_opt_in(store, org),
            events=list_comms_events(store, org, provider=provider, limit=limit),
        )

    @fastapi_app.post("/v1/webhooks/slack", response_model=None)
    async def slack_webhook(
        request: WebhookRequest,
        org_id: str | None = None,
        x_slack_signature: str = Header(default="", alias="X-Slack-Signature"),
        x_slack_request_timestamp: str = Header(default="", alias="X-Slack-Request-Timestamp"),
    ) -> dict[str, Any]:
        """Slack Events API intake — HMAC-verified, consent-gated."""
        payload_body = await _read_bounded_webhook_body(request)
        secret = os.environ.get("ATTESTLINE_SLACK_SIGNING_SECRET", "")
        if not secret:
            raise HTTPException(
                status_code=503,
                detail="Slack ingestion is not configured on this deployment",
            )
        if not verify_slack_signature(
            payload_body,
            x_slack_request_timestamp,
            x_slack_signature,
            secret,
        ):
            _audit("webhook_signature_invalid", provider="slack")
            raise HTTPException(status_code=401, detail="Invalid Slack webhook signature")
        try:
            data = _decode_webhook_json(payload_body, request.headers.get("content-type", ""))
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        if not isinstance(data, dict):
            raise HTTPException(status_code=422, detail="Webhook payload must be a JSON object")
        challenge = slack_challenge(data)
        if challenge is not None:
            return {"challenge": challenge}
        org = _artifact_org(None, org_id)
        store = _require_artifact_store()
        if not comms_opt_in(store, org):
            _audit("comms_ingest_denied", org_id=org, provider="slack")
            return {
                "status": "ignored",
                "reason": "org has not opted in to comms ingestion",
            }
        summary = parse_slack_event(data)
        if summary is None:
            return {"status": "ignored", "event_type": data.get("type")}
        # Dedup only once we know the event will be stored — an ignored
        # delivery must not burn the delivery id for a later retry.
        if (
            dup := _check_duplicate_delivery(
                "slack", str(data.get("event_id") or summary.external_id)
            )
        ) is not None:
            return dup
        view = record_comms_event(store, org, summary, actor="slack-webhook")
        _audit(
            "comms_event_recorded",
            org_id=org,
            provider="slack",
            event_type=summary.event_type,
        )
        return {"status": "recorded", "artifact_id": view.artifact_id}

    @fastapi_app.post("/v1/webhooks/notion", response_model=None)
    async def notion_webhook(
        request: WebhookRequest,
        org_id: str | None = None,
        x_notion_signature: str = Header(default="", alias="X-Notion-Signature"),
    ) -> dict[str, Any]:
        """Notion webhook intake — HMAC-verified, consent-gated."""
        payload_body = await _read_bounded_webhook_body(request)
        secret = os.environ.get("ATTESTLINE_NOTION_WEBHOOK_SECRET", "")
        if not secret:
            raise HTTPException(
                status_code=503,
                detail="Notion ingestion is not configured on this deployment",
            )
        if not verify_notion_signature(payload_body, x_notion_signature, secret):
            _audit("webhook_signature_invalid", provider="notion")
            raise HTTPException(status_code=401, detail="Invalid Notion webhook signature")
        try:
            data = _decode_webhook_json(payload_body, request.headers.get("content-type", ""))
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        if not isinstance(data, dict):
            raise HTTPException(status_code=422, detail="Webhook payload must be a JSON object")
        challenge = notion_challenge(data)
        if challenge is not None:
            return {"verification_token": challenge}
        org = _artifact_org(None, org_id)
        store = _require_artifact_store()
        if not comms_opt_in(store, org):
            _audit("comms_ingest_denied", org_id=org, provider="notion")
            return {
                "status": "ignored",
                "reason": "org has not opted in to comms ingestion",
            }
        summary = parse_notion_event(data)
        if summary is None:
            return {"status": "ignored", "event_type": data.get("type")}
        if (
            dup := _check_duplicate_delivery("notion", str(data.get("id") or summary.external_id))
        ) is not None:
            return dup
        view = record_comms_event(store, org, summary, actor="notion-webhook")
        _audit(
            "comms_event_recorded",
            org_id=org,
            provider="notion",
            event_type=summary.event_type,
        )
        return {"status": "recorded", "artifact_id": view.artifact_id}

    @fastapi_app.get("/v1/playbooks", response_model=PlaybookReport)
    def playbooks_endpoint(
        authorization: str = Header(default="", alias="Authorization"),
        x_attestline_token: str = Header(default="", alias="X-Attestline-Token"),
    ) -> PlaybookReport:
        """Playbook catalog + verified-usage stats from audit events."""
        org_id = _require_auth(api_token, authorization, x_attestline_token, org_registry)
        events: list[AuditEvent] = []
        configured = resolved_audit_store is not None
        if resolved_audit_store is not None:
            events = resolved_audit_store.query(
                org_id=org_id or None,
                event="agent_workflow_run",
                limit=500,
            )
        return build_playbook_report(events, configured=configured)

    @fastapi_app.get("/v1/audit-runs", response_model=AuditRunsResponse)
    def audit_runs_endpoint(
        limit: int = 100,
        authorization: str = Header(default="", alias="Authorization"),
        x_attestline_token: str = Header(default="", alias="X-Attestline-Token"),
    ) -> AuditRunsResponse:
        caller_org = _require_auth(api_token, authorization, x_attestline_token, org_registry)
        if resolved_run_history_store is None:
            return AuditRunsResponse(configured=False, runs=[])
        # Tenant callers see only their own org's runs; admin/open mode sees all.
        runs = resolved_run_history_store.query(
            org_id=caller_org if caller_org is not None else None,
            limit=max(1, min(limit, 500)),
        )
        return AuditRunsResponse(configured=True, runs=runs)

    @fastapi_app.get("/v1/dashboard", response_model=OrgDashboardSummary)
    def dashboard_endpoint(
        repo_root: str = ".",
        prd_path: str = "PROJECT_SPEC.md",
        authorization: str = Header(default="", alias="Authorization"),
        x_attestline_token: str = Header(default="", alias="X-Attestline-Token"),
    ) -> OrgDashboardSummary:
        org_id = _require_auth(api_token, authorization, x_attestline_token, org_registry)
        repo_path = _resolve_allowed_repo_root(
            repo_root, allowed_workspace_root, org_id, org_registry
        )
        prd_file = (repo_path / prd_path).resolve()
        prd_markdown = (
            prd_file.read_text(encoding="utf-8")
            if prd_file.is_relative_to(repo_path) and prd_file.is_file()
            else ""
        )
        repo_map = cache.get_or_index(repo_path, scope=org_id or "")
        flags = extract_feature_flags(repo_path)
        drift_report = check_spec_drift(
            prd_markdown,
            repo_map,
            prd_path=prd_path,
            repo_root=repo_path,
        )
        scope_coverage = compute_scope_coverage(prd_markdown, repo_map)
        checklist = generate_edge_case_checklist(
            repo_map,
            prd_markdown=prd_markdown or None,
            repo_root=repo_path,
        )
        return OrgDashboardSummary(
            repo_root=repo_map.repo_root,
            models_count=len(repo_map.models),
            routes_count=len(repo_map.routes),
            telemetry_count=len(repo_map.telemetry),
            adrs_count=len(repo_map.adrs),
            feature_flags_count=len(flags),
            alignment_score=drift_report.alignment_score.overall_score,
            scope_coverage_percent=scope_coverage.coverage_percent,
            p0_checklist_items=checklist.p0_count,
            status=drift_report.status,
        )

    # --- Org administration ------------------------------------------------
    # All mutations are admin-gated: an org key is itself an org credential,
    # so letting one mint or revoke keys would be privilege persistence.
    # Org keys get read-only access to their own org via /v1/orgs/me.

    # Self-serve signup: unauthenticated org creation, throttled per client
    # IP far below the global limiter so a scripted caller cannot mint
    # unbounded orgs. Deployments that don't want open signup set
    # ATTESTLINE_SIGNUP_ENABLED=0.
    signup_enabled = os.environ.get("ATTESTLINE_SIGNUP_ENABLED", "1").strip().lower() not in {
        "0",
        "false",
        "no",
    }
    signup_limiter = _SlidingWindowRateLimiter(5, window_seconds=3600.0)

    @fastapi_app.post("/v1/signup", response_model=OrgCreateResponse, status_code=201)
    def signup_endpoint(
        payload: OrgCreateRequest,
        request: WebhookRequest,
    ) -> OrgCreateResponse:
        if not signup_enabled:
            raise HTTPException(status_code=404, detail="Signup is disabled")
        registry = _require_org_registry(org_registry)
        client_ip = _extract_client_ip(request, trust_proxy=effective_trust_proxy)
        if not signup_limiter.allow(client_ip):
            _audit("signup_rate_limited", org_id="", client_ip=client_ip)
            raise HTTPException(
                status_code=429,
                detail="Too many signup attempts — try again later",
                headers={"Retry-After": "3600"},
            )
        try:
            org, api_key = registry.create_org(payload.name, org_id=payload.org_id)
        except OrgRegistryError as exc:
            detail = str(exc)
            status = 409 if "already exists" in detail else 400
            raise HTTPException(status_code=status, detail=detail) from exc
        _audit(
            "org_signup",
            org_id=org.org_id,
            client_ip=client_ip,
        )
        return OrgCreateResponse(org=_org_view(org), api_key=api_key)

    @fastapi_app.get("/v1/orgs", response_model=OrgListResponse)
    def list_orgs_endpoint(
        authorization: str = Header(default="", alias="Authorization"),
        x_attestline_token: str = Header(default="", alias="X-Attestline-Token"),
    ) -> OrgListResponse:
        _require_admin(api_token, authorization, x_attestline_token, org_registry)
        registry = _require_org_registry(org_registry)
        return OrgListResponse(orgs=[_org_view(org) for org in registry.list_orgs()])

    @fastapi_app.post("/v1/orgs", response_model=OrgCreateResponse, status_code=201)
    def create_org_endpoint(
        payload: OrgCreateRequest,
        authorization: str = Header(default="", alias="Authorization"),
        x_attestline_token: str = Header(default="", alias="X-Attestline-Token"),
    ) -> OrgCreateResponse:
        _require_admin(api_token, authorization, x_attestline_token, org_registry)
        registry = _require_org_registry(org_registry)
        try:
            org, api_key = registry.create_org(payload.name, org_id=payload.org_id)
        except OrgRegistryError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return OrgCreateResponse(org=_org_view(org), api_key=api_key)

    @fastapi_app.get("/v1/orgs/me", response_model=OrgView)
    def org_me_endpoint(
        authorization: str = Header(default="", alias="Authorization"),
        x_attestline_token: str = Header(default="", alias="X-Attestline-Token"),
    ) -> OrgView:
        caller_org = _require_auth(api_token, authorization, x_attestline_token, org_registry)
        if caller_org is None or org_registry is None:
            raise HTTPException(
                status_code=404,
                detail="Org context requires an org API key",
            )
        org = org_registry.get_org(caller_org)
        if org is None:
            raise HTTPException(status_code=404, detail="Org not found")
        return _org_view(org)

    @fastapi_app.post(
        "/v1/orgs/{org_id}/keys",
        response_model=OrgKeyIssueResponse,
        status_code=201,
    )
    def issue_org_key_endpoint(
        org_id: str,
        payload: OrgKeyIssueRequest,
        authorization: str = Header(default="", alias="Authorization"),
        x_attestline_token: str = Header(default="", alias="X-Attestline-Token"),
    ) -> OrgKeyIssueResponse:
        _require_org_admin(org_id, api_token, authorization, x_attestline_token, org_registry)
        registry = _require_org_registry(org_registry)
        try:
            api_key = registry.issue_key(org_id, label=payload.label, role=payload.role)
        except OrgRegistryError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return OrgKeyIssueResponse(key_id=_parse_issued_key_id(api_key), api_key=api_key)

    @fastapi_app.post("/v1/orgs/{org_id}/keys/{key_id}/revoke")
    def revoke_org_key_endpoint(
        org_id: str,
        key_id: str,
        authorization: str = Header(default="", alias="Authorization"),
        x_attestline_token: str = Header(default="", alias="X-Attestline-Token"),
    ) -> dict[str, Any]:
        _require_org_admin(org_id, api_token, authorization, x_attestline_token, org_registry)
        registry = _require_org_registry(org_registry)
        org = registry.get_org(org_id)
        if org is None or not any(key.key_id == key_id for key in org.keys):
            raise HTTPException(status_code=404, detail="Key not found")
        if not registry.revoke_key(key_id):
            raise HTTPException(status_code=409, detail="Key already revoked")
        return {"revoked": True, "key_id": key_id}

    @fastapi_app.put("/v1/orgs/{org_id}/roots", response_model=OrgView)
    def set_org_roots_endpoint(
        org_id: str,
        payload: OrgRootsRequest,
        authorization: str = Header(default="", alias="Authorization"),
        x_attestline_token: str = Header(default="", alias="X-Attestline-Token"),
    ) -> OrgView:
        # Roots are the tenant authorization boundary — deployment-admin
        # only. An org-admin key must not be able to self-grant another
        # tenant's repositories on a shared deployment.
        _require_admin(api_token, authorization, x_attestline_token, org_registry)
        registry = _require_org_registry(org_registry)
        try:
            updated = registry.set_workspace_roots(org_id, list(payload.workspace_roots))
        except OrgRegistryError as exc:
            detail = str(exc)
            status = 404 if "does not exist" in detail else 400
            raise HTTPException(status_code=status, detail=detail) from exc
        return _org_view(updated)

    @fastapi_app.post("/v1/orgs/{org_id}/roots/remove", response_model=OrgView)
    def remove_org_root_endpoint(
        org_id: str,
        payload: OrgRootRemoveRequest,
        authorization: str = Header(default="", alias="Authorization"),
        x_attestline_token: str = Header(default="", alias="X-Attestline-Token"),
    ) -> OrgView:
        # Disconnecting narrows access — it cannot grant another tenant's
        # repos the way PUT /roots can, so org-admin keys are allowed here
        # even though they cannot rewrite the full root list.
        _require_org_admin(org_id, api_token, authorization, x_attestline_token, org_registry)
        registry = _require_org_registry(org_registry)
        try:
            updated = registry.remove_workspace_root(org_id, payload.root)
        except OrgRegistryError as exc:
            detail = str(exc)
            status = 404 if "does not exist" in detail else 400
            raise HTTPException(status_code=status, detail=detail) from exc
        # Purge the disconnected repo's cached index for this org scope so
        # no stale RepoMap keeps serving reads after access is revoked.
        cache.clear_root(org_id, Path(payload.root))
        _audit(
            "repo_disconnected",
            org_id=org_id,
            root=str(Path(payload.root).resolve()),
            remaining_roots=updated.workspace_roots,
        )
        return _org_view(updated)

    @fastapi_app.put("/v1/orgs/{org_id}/github-orgs", response_model=OrgView)
    def set_org_github_orgs_endpoint(
        org_id: str,
        payload: OrgGitHubOrgsRequest,
        authorization: str = Header(default="", alias="Authorization"),
        x_attestline_token: str = Header(default="", alias="X-Attestline-Token"),
    ) -> OrgView:
        # The GitHub-org allowlist is the SSO membership boundary —
        # deployment-admin only, like workspace roots.
        _require_admin(api_token, authorization, x_attestline_token, org_registry)
        registry = _require_org_registry(org_registry)
        try:
            updated = registry.set_github_orgs(org_id, list(payload.github_orgs))
        except OrgRegistryError as exc:
            detail = str(exc)
            status = 404 if "does not exist" in detail else 400
            raise HTTPException(status_code=status, detail=detail) from exc
        return _org_view(updated)

    @fastapi_app.put("/v1/orgs/{org_id}/quota", response_model=OrgView)
    def set_org_quota_endpoint(
        org_id: str,
        payload: OrgQuotaRequest,
        authorization: str = Header(default="", alias="Authorization"),
        x_attestline_token: str = Header(default="", alias="X-Attestline-Token"),
    ) -> OrgView:
        # The plan/quota boundary is billing policy — deployment-admin only.
        _require_admin(api_token, authorization, x_attestline_token, org_registry)
        registry = _require_org_registry(org_registry)
        try:
            updated = registry.set_monthly_quota(org_id, payload.monthly_request_quota)
        except OrgRegistryError as exc:
            detail = str(exc)
            status = 404 if "does not exist" in detail else 400
            raise HTTPException(status_code=status, detail=detail) from exc
        return _org_view(updated)

    @fastapi_app.delete("/v1/orgs/{org_id}", status_code=204)
    def delete_org_endpoint(
        org_id: str,
        purge: bool = False,
        authorization: str = Header(default="", alias="Authorization"),
        x_attestline_token: str = Header(default="", alias="X-Attestline-Token"),
    ) -> None:
        # Dissolution is irreversible tenant teardown — deployment-admin
        # only, like workspace roots and quotas. Deleting the org record
        # retires every key it held immediately; `purge=true` also destroys
        # the org's artifacts and field definitions (the offboarding path
        # ISO 27001 A.8.10 / GDPR erasure requires).
        _require_admin(api_token, authorization, x_attestline_token, org_registry)
        registry = _require_org_registry(org_registry)
        org = registry.get_org(org_id)
        if org is None:
            raise HTTPException(status_code=404, detail="Org not found")
        store = artifact_store
        if store is not None:
            remaining = len(store.list_artifacts(org_id)) + len(
                store.list_field_defs(org_id)
            )
            if remaining and not purge:
                raise HTTPException(
                    status_code=409,
                    detail=(
                        f"Org owns {remaining} artifact/field record(s); "
                        "pass purge=true to delete them with the org"
                    ),
                )
            purged = purge_org_artifacts(store, org_id)
        else:
            purged = (0, 0)
        for root in org.workspace_roots:
            cache.clear_root(org_id, Path(root))
        if registry.delete_org(org_id) is None:
            raise HTTPException(status_code=404, detail="Org not found")
        _audit(
            "org_dissolved",
            org_id=org_id,
            keys_retired=len(org.keys),
            artifacts=purged[0],
            field_defs=purged[1],
        )

    # --- Product artifacts -------------------------------------------------
    # The PM-workspace entity layer: durable, org-owned artifacts with typed
    # evidence links. Org credentials (alk_ keys, als_ sessions) read and
    # write only their own org's artifacts — tenant isolation is enforced by
    # binding every store call to the resolved org_id. The deployment admin
    # token may act on any org via ?org_id= (default: "default").

    def _require_artifact_store() -> ArtifactStore:
        if artifact_store is None:
            raise HTTPException(status_code=404, detail="Artifact store is not configured")
        return artifact_store

    def _artifact_org(resolved_org_id: str | None, requested_org_id: str | None) -> str:
        # Org credentials are bound to their own org — a requested org_id
        # from an org key is ignored, never honored (no cross-tenant write).
        if resolved_org_id is not None:
            return resolved_org_id
        if requested_org_id:
            if not _ORG_ID_RE.match(requested_org_id):
                raise HTTPException(status_code=400, detail="Invalid org_id")
            return requested_org_id
        return DEFAULT_ORG_ID

    def _artifact_view(art: Artifact) -> ArtifactView:
        return ArtifactView(
            artifact_id=art.artifact_id,
            org_id=art.org_id,
            kind=art.kind,
            title=art.title,
            body=art.body,
            product=art.product,
            attrs=dict(art.attrs),
            links=[
                EvidenceLinkView(
                    kind=l.kind,
                    ref=l.ref,
                    note=l.note,
                    verified_at=l.verified_at,
                )
                for l in art.links
            ],
            created_at=art.created_at,
            updated_at=art.updated_at,
            created_by=art.created_by,
        )

    def _artifact_auth(authorization: str, x_attestline_token: str) -> str | None:
        return _require_auth(api_token, authorization, x_attestline_token, org_registry)

    @fastapi_app.get("/v1/artifacts", response_model=ArtifactListResponse)
    def list_artifacts_endpoint(
        kind: str | None = None,
        product: str | None = None,
        org_id: str | None = None,
        authorization: str = Header(default="", alias="Authorization"),
        x_attestline_token: str = Header(default="", alias="X-Attestline-Token"),
    ) -> ArtifactListResponse:
        resolved = _artifact_auth(authorization, x_attestline_token)
        store = _require_artifact_store()
        org = _artifact_org(resolved, org_id)
        try:
            arts = store.list_artifacts(org, kind=kind, product=product)
        except ArtifactStoreError as exc:
            raise HTTPException(status_code=500, detail=str(exc)) from exc
        return ArtifactListResponse(artifacts=[_artifact_view(a) for a in arts])

    @fastapi_app.post("/v1/artifacts", response_model=ArtifactView, status_code=201)
    def create_artifact_endpoint(
        payload: ArtifactCreateRequest,
        authorization: str = Header(default="", alias="Authorization"),
        x_attestline_token: str = Header(default="", alias="X-Attestline-Token"),
    ) -> ArtifactView:
        resolved = _artifact_auth(authorization, x_attestline_token)
        store = _require_artifact_store()
        org = _artifact_org(resolved, payload.org_id)
        try:
            art = store.create_artifact(
                org,
                payload.kind,
                payload.title,
                body=payload.body,
                product=payload.product,
                attrs=payload.attrs,
                links=[
                    EvidenceLink(
                        kind=l.kind,
                        ref=l.ref,
                        note=l.note,
                        verified_at=l.verified_at,
                    )
                    for l in payload.links
                ],
                created_by="api",
            )
        except FieldDefinitionError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except ArtifactStoreError as exc:
            raise HTTPException(status_code=500, detail=str(exc)) from exc
        _audit(
            "artifact_created",
            org_id=org,
            artifact_id=art.artifact_id,
            kind=art.kind,
        )
        return _artifact_view(art)

    @fastapi_app.post(
        "/v1/artifacts/ingest",
        response_model=ArtifactIngestResponse,
        status_code=201,
    )
    def ingest_artifacts_endpoint(
        payload: ArtifactIngestRequest,
        org_id: str | None = None,
        authorization: str = Header(default="", alias="Authorization"),
        x_attestline_token: str = Header(default="", alias="X-Attestline-Token"),
    ) -> ArtifactIngestResponse:
        resolved = _artifact_auth(authorization, x_attestline_token)
        store = _require_artifact_store()
        org = _artifact_org(resolved, payload.org_id or org_id)
        try:
            items = parse_feedback(payload.content, payload.format)
        except IngestError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        # Validate the whole batch against field definitions before
        # persisting anything — a mid-batch failure must not leave a
        # partial import that duplicates on retry.
        prod = payload.product or ""
        defaults = dict(payload.attrs or {})
        try:
            defs = store.list_field_defs(org)
            prepared: list[tuple[dict[str, Any], dict[str, Any]]] = []
            for item in items:
                attrs = dict(defaults)
                attrs.update(item["attrs"])
                attrs["ingest_format"] = payload.format
                # CSV/JSON cells arrive as strings — coerce declared
                # number/boolean fields before validating, matching
                # the CLI ingest path.
                attrs = coerce_attrs_for_fields(defs, prod, attrs)
                validate_attrs_against_fields(
                    effective_fields(defs, prod),
                    attrs,
                    enforce_required=True,
                )
                prepared.append((item, attrs))
        except FieldDefinitionError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        created: list[ArtifactView] = []
        try:
            for item, attrs in prepared:
                art = store.create_artifact(
                    org,
                    "source",
                    item["title"],
                    body=item["body"],
                    product=payload.product,
                    attrs=attrs,
                    created_by="ingest",
                )
                created.append(_artifact_view(art))
        except FieldDefinitionError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except ArtifactStoreError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        _audit(
            "artifact_ingested",
            org_id=org,
            count=len(created),
            ingest_format=payload.format,
        )
        return ArtifactIngestResponse(created=len(created), artifacts=created)

    def _score_for(art: Artifact) -> dict[str, Any]:
        verified = sum(1 for link in art.links if link.verified_at)
        return score_artifact(
            art.artifact_id,
            art.attrs,
            link_count=len(art.links),
            verified_links=verified,
        ).model_dump()

    @fastapi_app.get("/v1/artifacts/decisions", response_model=DecisionLogResponse)
    def artifact_decisions_endpoint(
        product: str | None = None,
        org_id: str | None = None,
        authorization: str = Header(default="", alias="Authorization"),
        x_attestline_token: str = Header(default="", alias="X-Attestline-Token"),
    ) -> DecisionLogResponse:
        resolved = _artifact_auth(authorization, x_attestline_token)
        store = _require_artifact_store()
        org = _artifact_org(resolved, org_id)
        log = decision_log(store, org, product=product or "")
        return DecisionLogResponse(
            org_id=log.org_id,
            entries=[e.model_dump() for e in log.entries],
            current=[e.model_dump() for e in log.current],
            historical=[e.model_dump() for e in log.historical],
            counts=log.counts,
        )

    @fastapi_app.post(
        "/v1/artifacts/decisions/supersede",
        response_model=DecisionSupersedeResponse,
    )
    def artifact_decision_supersede_endpoint(
        payload: DecisionSupersedeRequest,
        org_id: str | None = None,
        authorization: str = Header(default="", alias="Authorization"),
        x_attestline_token: str = Header(default="", alias="X-Attestline-Token"),
    ) -> DecisionSupersedeResponse:
        resolved = _artifact_auth(authorization, x_attestline_token)
        store = _require_artifact_store()
        org = _artifact_org(resolved, org_id)
        try:
            old, new = supersede_decision(store, org, payload.artifact_id, payload.superseded_by)
        except ArtifactStoreError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        _audit(
            "artifact_decision_superseded",
            org_id=org,
            artifact_id=payload.artifact_id,
            superseded_by=payload.superseded_by,
        )
        return DecisionSupersedeResponse(old=_artifact_view(old), new=_artifact_view(new))

    @fastapi_app.get("/v1/artifacts/scores", response_model=ArtifactScoresResponse)
    def artifact_scores_endpoint(
        kind: str | None = None,
        product: str | None = None,
        org_id: str | None = None,
        authorization: str = Header(default="", alias="Authorization"),
        x_attestline_token: str = Header(default="", alias="X-Attestline-Token"),
    ) -> ArtifactScoresResponse:
        resolved = _artifact_auth(authorization, x_attestline_token)
        store = _require_artifact_store()
        org = _artifact_org(resolved, org_id)
        arts = store.list_artifacts(org, kind=kind, product=product)
        scored = [_score_for(a) for a in arts]
        scored.sort(
            key=lambda s: (s["score"] is not None, s["score"] or 0),
            reverse=True,
        )
        return ArtifactScoresResponse(scores=scored)

    @fastapi_app.get("/v1/roadmap", response_model=RoadmapView)
    def roadmap_endpoint(
        product: str = "",
        org_id: str | None = None,
        authorization: str = Header(default="", alias="Authorization"),
        x_attestline_token: str = Header(default="", alias="X-Attestline-Token"),
    ) -> RoadmapView:
        resolved = _artifact_auth(authorization, x_attestline_token)
        store = _require_artifact_store()
        org = _artifact_org(resolved, org_id)
        return compute_roadmap(store, org, product=product)

    @fastapi_app.get("/v1/onboarding", response_model=OnboardingStatus)
    def onboarding_endpoint(
        org_id: str | None = None,
        authorization: str = Header(default="", alias="Authorization"),
        x_attestline_token: str = Header(default="", alias="X-Attestline-Token"),
    ) -> OnboardingStatus:
        resolved = _artifact_auth(authorization, x_attestline_token)
        store = _require_artifact_store()
        org = _artifact_org(resolved, org_id)
        return compute_onboarding(store, org)

    @fastapi_app.get("/v1/prd/draft", response_model=PRDDraft)
    def prd_draft_endpoint(
        product: str = "",
        org_id: str | None = None,
        use_llm: bool = False,
        authorization: str = Header(default="", alias="Authorization"),
        x_attestline_token: str = Header(default="", alias="X-Attestline-Token"),
    ) -> PRDDraft:
        resolved = _artifact_auth(authorization, x_attestline_token)
        store = _require_artifact_store()
        org = _artifact_org(resolved, org_id)
        llm = default_llm_client() if use_llm else None
        return draft_prd(store, org, product=product, llm_client=llm)

    @fastapi_app.get(
        "/v1/artifacts/{artifact_id}/experiment",
        response_model=ExperimentReportResponse,
    )
    def artifact_experiment_endpoint(
        artifact_id: str,
        repo_root: str | None = None,
        org_id: str | None = None,
        authorization: str = Header(default="", alias="Authorization"),
        x_attestline_token: str = Header(default="", alias="X-Attestline-Token"),
    ) -> ExperimentReportResponse:
        resolved = _artifact_auth(authorization, x_attestline_token)
        store = _require_artifact_store()
        org = _artifact_org(resolved, org_id)
        art = store.get_artifact(org, artifact_id)
        if art is None:
            raise HTTPException(status_code=404, detail="Artifact not found")
        rmap: RepoMap | None = None
        rpath: Path | None = None
        if repo_root:
            rpath = _resolve_allowed_repo_root(
                repo_root, allowed_workspace_root, resolved, org_registry
            )
            rmap = cache.get_or_index(rpath, scope=org or "")
        report = compute_experiment(art, repo_map=rmap, repo_root=rpath)
        return ExperimentReportResponse(
            artifact_id=report.artifact_id,
            title=report.title,
            kind=report.kind,
            status=report.status,
            flag_key=report.flag_key,
            flag_sites=report.flag_sites,
            metrics=report.metrics,
            metrics_indexed=report.metrics_indexed,
            metrics_missing=report.metrics_missing,
            detail=report.detail,
        )

    @fastapi_app.get(
        "/v1/artifacts/{artifact_id}/readiness",
        response_model=ReadinessReportResponse,
    )
    def artifact_readiness_endpoint(
        artifact_id: str,
        repo_root: str | None = None,
        org_id: str | None = None,
        authorization: str = Header(default="", alias="Authorization"),
        x_attestline_token: str = Header(default="", alias="X-Attestline-Token"),
    ) -> ReadinessReportResponse:
        resolved = _artifact_auth(authorization, x_attestline_token)
        store = _require_artifact_store()
        org = _artifact_org(resolved, org_id)
        art = store.get_artifact(org, artifact_id)
        if art is None:
            raise HTTPException(status_code=404, detail="Artifact not found")
        rmap: RepoMap | None = None
        rpath: Path | None = None
        if repo_root:
            rpath = _resolve_allowed_repo_root(
                repo_root, allowed_workspace_root, resolved, org_registry
            )
            rmap = cache.get_or_index(rpath, scope=org or "")
        report = compute_readiness(store, org, art, repo_map=rmap, repo_root=rpath)
        return ReadinessReportResponse(
            artifact_id=report.artifact_id,
            title=report.title,
            kind=report.kind,
            verdict=report.verdict,
            requirements=[r.model_dump() for r in report.requirements],
            counts=report.counts,
        )

    @fastapi_app.get(
        "/v1/artifacts/{artifact_id}/freshness",
        response_model=ArtifactFreshnessResponse,
    )
    def artifact_freshness_endpoint(
        artifact_id: str,
        repo_root: str | None = None,
        org_id: str | None = None,
        authorization: str = Header(default="", alias="Authorization"),
        x_attestline_token: str = Header(default="", alias="X-Attestline-Token"),
    ) -> ArtifactFreshnessResponse:
        resolved = _artifact_auth(authorization, x_attestline_token)
        store = _require_artifact_store()
        org = _artifact_org(resolved, org_id)
        art = store.get_artifact(org, artifact_id)
        if art is None:
            raise HTTPException(status_code=404, detail="Artifact not found")
        rmap: RepoMap | None = None
        rpath: Path | None = None
        if repo_root:
            rpath = _resolve_allowed_repo_root(
                repo_root, allowed_workspace_root, resolved, org_registry
            )
            rmap = cache.get_or_index(rpath, scope=org or "")
        results = [
            check_link_freshness(store, org, link, repo_map=rmap, repo_root=rpath)
            for link in art.links
        ]
        counts: dict[str, int] = {}
        for r in results:
            counts[r.status] = counts.get(r.status, 0) + 1
        return ArtifactFreshnessResponse(links=[r.model_dump() for r in results], counts=counts)

    @fastapi_app.post(
        "/v1/artifacts/{artifact_id}/handoff",
        response_model=HandoffResponse,
    )
    def artifact_handoff_endpoint(
        artifact_id: str,
        payload: HandoffRequest,
        org_id: str | None = None,
        authorization: str = Header(default="", alias="Authorization"),
        x_attestline_token: str = Header(default="", alias="X-Attestline-Token"),
    ) -> HandoffResponse:
        resolved = _artifact_auth(authorization, x_attestline_token)
        store = _require_artifact_store()
        org = _artifact_org(resolved, org_id or payload.org_id)
        if effective_keelway_gateway is None:
            raise HTTPException(
                status_code=503,
                detail=(
                    "Keelway gateway is not configured — set "
                    "ATTESTLINE_KEELWAY_URL and ATTESTLINE_KEELWAY_TOKEN"
                ),
            )
        tool = (payload.tool or "").strip() or configured_keelway_tool()
        try:
            receipt = handoff_requirement(
                store,
                org,
                artifact_id,
                gateway=effective_keelway_gateway,
                tool=tool,
                extra_arguments=payload.arguments,
                gateway_label=effective_keelway_gateway.endpoint
                if hasattr(effective_keelway_gateway, "endpoint")
                else "",
            )
        except ArtifactStoreError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except HandoffError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        _audit(
            "artifact_handoff",
            org_id=org,
            artifact_id=artifact_id,
            status=receipt.status,
            trace_id=receipt.trace_id,
        )
        return HandoffResponse(
            artifact_id=receipt.artifact_id,
            org_id=receipt.org_id,
            status=receipt.status,
            tool=receipt.tool,
            trace_id=receipt.trace_id,
            gateway=receipt.gateway,
            detail=receipt.detail,
            at=receipt.at,
        )

    @fastapi_app.get("/v1/artifacts/{artifact_id}/score", response_model=PriorityScore)
    def artifact_score_endpoint(
        artifact_id: str,
        org_id: str | None = None,
        authorization: str = Header(default="", alias="Authorization"),
        x_attestline_token: str = Header(default="", alias="X-Attestline-Token"),
    ) -> PriorityScore:
        resolved = _artifact_auth(authorization, x_attestline_token)
        store = _require_artifact_store()
        org = _artifact_org(resolved, org_id)
        art = store.get_artifact(org, artifact_id)
        if art is None:
            raise HTTPException(status_code=404, detail="Artifact not found")
        verified = sum(1 for link in art.links if link.verified_at)
        return score_artifact(
            art.artifact_id,
            art.attrs,
            link_count=len(art.links),
            verified_links=verified,
        )

    @fastapi_app.get("/v1/artifacts/{artifact_id}", response_model=ArtifactView)
    def get_artifact_endpoint(
        artifact_id: str,
        org_id: str | None = None,
        authorization: str = Header(default="", alias="Authorization"),
        x_attestline_token: str = Header(default="", alias="X-Attestline-Token"),
    ) -> ArtifactView:
        resolved = _artifact_auth(authorization, x_attestline_token)
        store = _require_artifact_store()
        org = _artifact_org(resolved, org_id)
        art = store.get_artifact(org, artifact_id)
        if art is None:
            raise HTTPException(status_code=404, detail="Artifact not found")
        return _artifact_view(art)

    @fastapi_app.patch("/v1/artifacts/{artifact_id}", response_model=ArtifactView)
    def update_artifact_endpoint(
        artifact_id: str,
        payload: ArtifactUpdateRequest,
        org_id: str | None = None,
        authorization: str = Header(default="", alias="Authorization"),
        x_attestline_token: str = Header(default="", alias="X-Attestline-Token"),
    ) -> ArtifactView:
        resolved = _artifact_auth(authorization, x_attestline_token)
        store = _require_artifact_store()
        org = _artifact_org(resolved, org_id)
        try:
            art = store.update_artifact(
                org,
                artifact_id,
                title=payload.title,
                body=payload.body,
                product=payload.product,
                attrs=payload.attrs,
            )
        except FieldDefinitionError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except ArtifactStoreError as exc:
            raise HTTPException(status_code=500, detail=str(exc)) from exc
        if art is None:
            raise HTTPException(status_code=404, detail="Artifact not found")
        _audit("artifact_updated", org_id=org, artifact_id=artifact_id)
        return _artifact_view(art)

    @fastapi_app.delete("/v1/artifacts/{artifact_id}", status_code=204)
    def delete_artifact_endpoint(
        artifact_id: str,
        org_id: str | None = None,
        authorization: str = Header(default="", alias="Authorization"),
        x_attestline_token: str = Header(default="", alias="X-Attestline-Token"),
    ) -> None:
        resolved = _artifact_auth(authorization, x_attestline_token)
        store = _require_artifact_store()
        org = _artifact_org(resolved, org_id)
        if not store.delete_artifact(org, artifact_id):
            raise HTTPException(status_code=404, detail="Artifact not found")
        _audit("artifact_deleted", org_id=org, artifact_id=artifact_id)

    # --- Custom field definitions ------------------------------------------
    # Typed contracts over artifact attrs (M58). Definitions are org (and
    # optionally product) scoped; writes require org-admin because they
    # change what every subsequent artifact write must satisfy.

    def _field_view(f: FieldDefinition) -> FieldDefinitionView:
        return FieldDefinitionView(
            org_id=f.org_id,
            product=f.product,
            key=f.key,
            label=f.label,
            field_type=f.field_type,
            options=list(f.options),
            required=f.required,
            description=f.description,
            created_at=f.created_at,
            updated_at=f.updated_at,
        )

    @fastapi_app.get("/v1/fields", response_model=FieldListResponse)
    def list_fields_endpoint(
        product: str | None = None,
        org_id: str | None = None,
        authorization: str = Header(default="", alias="Authorization"),
        x_attestline_token: str = Header(default="", alias="X-Attestline-Token"),
    ) -> FieldListResponse:
        resolved = _artifact_auth(authorization, x_attestline_token)
        store = _require_artifact_store()
        org = _artifact_org(resolved, org_id)
        try:
            defs = store.list_field_defs(org, product=product)
        except ArtifactStoreError as exc:
            raise HTTPException(status_code=500, detail=str(exc)) from exc
        return FieldListResponse(fields=[_field_view(f) for f in defs])

    @fastapi_app.put("/v1/fields/{key}", response_model=FieldDefinitionView)
    def upsert_field_endpoint(
        key: str,
        payload: FieldUpsertRequest,
        product: str = "",
        org_id: str | None = None,
        authorization: str = Header(default="", alias="Authorization"),
        x_attestline_token: str = Header(default="", alias="X-Attestline-Token"),
    ) -> FieldDefinitionView:
        resolved = _artifact_auth(authorization, x_attestline_token)
        store = _require_artifact_store()
        org = _artifact_org(resolved, org_id or payload.org_id)
        _require_org_admin(
            org,
            api_token,
            authorization,
            x_attestline_token,
            org_registry,
        )
        field = FieldDefinition(
            org_id=org,
            product=product,
            key=key,
            label=payload.label,
            field_type=payload.field_type,
            options=list(payload.options),
            required=payload.required,
            description=payload.description,
        )
        try:
            saved = store.upsert_field_def(field)
        except FieldDefinitionError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except ArtifactStoreError as exc:
            raise HTTPException(status_code=500, detail=str(exc)) from exc
        _audit(
            "field_definition_upserted",
            org_id=org,
            product=product,
            key=key,
        )
        return _field_view(saved)

    @fastapi_app.delete("/v1/fields/{key}", status_code=204)
    def delete_field_endpoint(
        key: str,
        product: str = "",
        org_id: str | None = None,
        authorization: str = Header(default="", alias="Authorization"),
        x_attestline_token: str = Header(default="", alias="X-Attestline-Token"),
    ) -> None:
        resolved = _artifact_auth(authorization, x_attestline_token)
        store = _require_artifact_store()
        org = _artifact_org(resolved, org_id)
        _require_org_admin(
            org,
            api_token,
            authorization,
            x_attestline_token,
            org_registry,
        )
        try:
            deleted = store.delete_field_def(org, product, key)
        except ArtifactStoreError as exc:
            raise HTTPException(status_code=500, detail=str(exc)) from exc
        if not deleted:
            raise HTTPException(status_code=404, detail="Field not found")
        _audit(
            "field_definition_deleted",
            org_id=org,
            product=product,
            key=key,
        )

    def _verify_evidence_link(
        store: ArtifactStore,
        org: str,
        resolved_org_id: str | None,
        payload: ArtifactLinkRequest,
    ) -> str:
        """Validate a link ref, returning the verify stamp or raising 422."""
        repo_map: RepoMap | None = None
        repo_path: Path | None = None
        if payload.kind in {"contract", "telemetry"}:
            if not payload.repo_root:
                raise HTTPException(
                    status_code=422,
                    detail=f"repo_root is required to verify {payload.kind} refs",
                )
            repo_path = _resolve_allowed_repo_root(
                payload.repo_root,
                allowed_workspace_root,
                resolved_org_id,
                org_registry,
            )
            repo_map = cache.get_or_index(repo_path, scope=org or "")
        link = EvidenceLink(kind=payload.kind, ref=payload.ref, note=payload.note)
        try:
            return verify_evidence_link(store, org, link, repo_map=repo_map, repo_root=repo_path)
        except ArtifactStoreError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @fastapi_app.post("/v1/artifacts/{artifact_id}/links", response_model=ArtifactView)
    def add_artifact_link_endpoint(
        artifact_id: str,
        payload: ArtifactLinkRequest,
        org_id: str | None = None,
        authorization: str = Header(default="", alias="Authorization"),
        x_attestline_token: str = Header(default="", alias="X-Attestline-Token"),
    ) -> ArtifactView:
        resolved = _artifact_auth(authorization, x_attestline_token)
        store = _require_artifact_store()
        org = _artifact_org(resolved, org_id)
        verified_at: str | None = None
        if payload.verify:
            verified_at = _verify_evidence_link(store, org, resolved, payload)
        try:
            art = store.add_link(
                org,
                artifact_id,
                EvidenceLink(
                    kind=payload.kind,
                    ref=payload.ref,
                    note=payload.note,
                    verified_at=verified_at,
                ),
            )
        except ArtifactStoreError as exc:
            raise HTTPException(status_code=500, detail=str(exc)) from exc
        if art is None:
            raise HTTPException(status_code=404, detail="Artifact not found")
        _audit(
            "artifact_linked",
            org_id=org,
            artifact_id=artifact_id,
            link_kind=payload.kind,
        )
        return _artifact_view(art)

    @fastapi_app.delete(
        "/v1/artifacts/{artifact_id}/links/{link_kind}/{ref:path}",
        response_model=ArtifactView,
    )
    def remove_artifact_link_endpoint(
        artifact_id: str,
        link_kind: str,
        ref: str,
        org_id: str | None = None,
        authorization: str = Header(default="", alias="Authorization"),
        x_attestline_token: str = Header(default="", alias="X-Attestline-Token"),
    ) -> ArtifactView:
        resolved = _artifact_auth(authorization, x_attestline_token)
        store = _require_artifact_store()
        org = _artifact_org(resolved, org_id)
        art = store.remove_link(org, artifact_id, link_kind, ref)
        if art is None:
            raise HTTPException(status_code=404, detail="Artifact not found")
        _audit(
            "artifact_unlinked",
            org_id=org,
            artifact_id=artifact_id,
            link_kind=link_kind,
        )
        return _artifact_view(art)

    def _record_sso_member(org_id: str, login: str) -> None:
        """Upsert the SSO member directory entry.

        Directory bookkeeping must not fail sign-in — a store write error
        surfaces as an audit event, never a 500. The file backend's
        ``_save()`` raises ``OSError`` unchanged (full disk, unwritable
        store), so both failure shapes are caught here.
        """
        if org_registry is None:
            return
        try:
            org_registry.record_sso_sign_in(org_id, login)
        except (OSError, OrgRegistryError):
            _audit("sso_member_record_failed", org_id=org_id, login=login)

    @fastapi_app.get("/v1/auth/status", response_model=SSOStatusResponse)
    def auth_status() -> SSOStatusResponse:
        return SSOStatusResponse(
            github_sso=sso_config is not None,
            authorize_url=(
                f"{sso_config.api_base}/v1/auth/github/authorize" if sso_config is not None else ""
            ),
        )

    @fastapi_app.get("/v1/auth/github/authorize")
    def github_authorize() -> RedirectResponse:
        if sso_config is None:
            raise HTTPException(503, "github_sso_not_configured")
        state = new_state(sso_config.session_secret)
        response = RedirectResponse(
            status_code=302,
            url=build_authorize_url(sso_config, state),
        )
        # Bind the OAuth state to this browser (login-CSRF): the callback
        # requires the cookie to echo the signed state, so a callback URL
        # harvested from another browser cannot plant a session there.
        response.set_cookie(
            "attestline_sso_state",
            state,
            max_age=600,
            httponly=True,
            samesite="lax",
            secure=sso_config.api_base.startswith("https://"),
        )
        return response

    @fastapi_app.get("/v1/auth/github/callback")
    def github_callback(
        code: str = "",
        state: str = "",
        attestline_sso_state: str = Cookie(default=""),
    ) -> RedirectResponse:
        """OAuth redirect target — resolves identity to a session token.

        On any failure the browser is redirected to the UI with an
        ``#sso_error`` fragment rather than an error page: the UI owns the
        sign-in UX, and fragments never reach server logs.
        """
        if sso_config is None:
            raise HTTPException(503, "github_sso_not_configured")

        def _ui_redirect(fragment: str) -> RedirectResponse:
            response = RedirectResponse(
                status_code=302,
                url=f"{sso_config.ui_url}/workspace{fragment}",
            )
            response.delete_cookie("attestline_sso_state")
            return response

        if (
            not code
            or attestline_sso_state != state
            or not verify_state(sso_config.session_secret, state)
        ):
            _audit("sso_denied", reason="bad_state")
            return _ui_redirect("#sso_error=bad_state")
        try:
            access_token = exchange_code(sso_config, code)
            login = fetch_user_login(sso_config, access_token)
            slugs = fetch_user_org_slugs(sso_config, access_token)
        except SSOError:
            _audit("sso_denied", reason="exchange_failed")
            return _ui_redirect("#sso_error=exchange_failed")
        org_ids: set[str] = set()
        if org_registry is not None:
            for slug in slugs:
                org_ids.update(org_registry.orgs_by_github_slug(slug))
        if not org_ids:
            _audit("sso_denied", reason="no_org", login=login)
            return _ui_redirect("#sso_error=no_org")
        if len(org_ids) == 1:
            org_id = next(iter(org_ids))
            _audit("sso_session_minted", org_id=org_id, login=login)
            _record_sso_member(org_id, login)
            token = mint_session(sso_config, login, org_id)
            return _ui_redirect(f"#sso_token={token}")
        pre_token = mint_pre_session(sso_config, login, sorted(org_ids))
        return _ui_redirect(f"#sso_pre={pre_token}")

    @fastapi_app.post("/v1/auth/github/select", response_model=SSOSessionResponse)
    def github_select(payload: SSOSelectRequest) -> SSOSessionResponse:
        if sso_config is None:
            raise HTTPException(503, "github_sso_not_configured")
        resolved = verify_pre_session(sso_config, payload.pre_token)
        if resolved is None:
            _audit("sso_denied", reason="bad_pre_session")
            raise HTTPException(401, "invalid_or_expired_pre_session")
        login, org_ids = resolved
        if payload.org_id not in org_ids:
            _audit(
                "sso_denied",
                reason="org_not_allowed",
                org_id=payload.org_id,
                login=login,
            )
            raise HTTPException(403, "org_not_in_pre_session")
        _audit("sso_session_minted", org_id=payload.org_id, login=login)
        _record_sso_member(payload.org_id, login)
        return SSOSessionResponse(
            token=mint_session(sso_config, login, payload.org_id),
            org_id=payload.org_id,
            login=login,
        )

    @fastapi_app.get("/v1/publish/providers", response_model=PublishProvidersResponse)
    def publish_providers_endpoint(
        authorization: str = Header(default="", alias="Authorization"),
        x_attestline_token: str = Header(default="", alias="X-Attestline-Token"),
    ) -> PublishProvidersResponse:
        _require_auth(api_token, authorization, x_attestline_token, org_registry)
        return PublishProvidersResponse(
            github=_resolve_publish_token("GITHUB_TOKEN", "ATTESTLINE_GITHUB_TOKEN") is not None,
            linear=_resolve_publish_token("LINEAR_API_KEY", "ATTESTLINE_LINEAR_API_KEY")
            is not None,
            jira=_resolve_publish_token("JIRA_API_TOKEN", "ATTESTLINE_JIRA_API_TOKEN") is not None,
        )

    @fastapi_app.post("/v1/publish", response_model=PublishResult)
    def publish_endpoint(
        payload: PublishCommentRequest,
        authorization: str = Header(default="", alias="Authorization"),
        x_attestline_token: str = Header(default="", alias="X-Attestline-Token"),
    ) -> PublishResult:
        _require_auth(api_token, authorization, x_attestline_token, org_registry)
        try:
            return _dispatch_publish(payload)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except (RuntimeError, OSError) as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    @fastapi_app.post("/v1/webhooks/github")
    async def github_webhook(
        request: WebhookRequest,
        background_tasks: BackgroundTasks,
        x_hub_signature_256: str = Header(default="", alias="X-Hub-Signature-256"),
        x_github_delivery: str = Header(default="", alias="X-GitHub-Delivery"),
        x_github_event: str = Header(default="", alias="X-GitHub-Event"),
    ) -> PRImpactReport | dict[str, Any]:
        payload_body = await _read_bounded_webhook_body(request)
        secret = (
            webhook_secret
            if webhook_secret is not None
            else os.environ.get("ATTESTLINE_WEBHOOK_SECRET", "")
        )
        if not verify_github_signature(payload_body, x_hub_signature_256, secret):
            _audit("webhook_signature_invalid", provider="github")
            raise HTTPException(status_code=401, detail="Invalid GitHub webhook signature")
        if (dup := _check_duplicate_delivery("github", x_github_delivery)) is not None:
            return dup
        try:
            content_type = request.headers.get("content-type", "")
            data = _decode_webhook_json(payload_body, content_type)
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        if isinstance(data, dict):
            if "zen" in data:
                return {"status": "pong", "hook_id": data.get("hook_id")}
            automation_events = (
                ("pull_request" in data and "prd_markdown" not in data)
                or "merge_group" in data
                or "check_run" in data
            )
            if automation_events:
                repo = data.get("repository")
                repo_name = repo.get("full_name") if isinstance(repo, dict) else None
                action = data.get("action")
                response: dict[str, Any] = {
                    "status": "accepted",
                    "action": action,
                    "pr_number": data.get("number"),
                    "repository": repo_name,
                }
                check_run = data.get("check_run")
                eligible = (
                    ("pull_request" in data and action in PR_AUTOMATION_ACTIONS)
                    or ("merge_group" in data and action == "checks_requested")
                    or (
                        isinstance(check_run, dict)
                        and action == "rerequested"
                        and check_run.get("name") == DEFAULT_CHECK_RUN_NAME
                    )
                )
                if (
                    eligible
                    and effective_github_app is not None
                    and effective_pr_automation
                    and isinstance(data.get("installation"), dict)
                ):
                    try:
                        pr_client = build_repo_client(
                            data,
                            github_app=effective_github_app,
                            api_base=effective_github_api_base,
                        )
                    except GitHubAutomationError:
                        response["automation"] = "skipped:no-installation"
                    else:
                        raw_prd = os.environ.get("ATTESTLINE_PRD_PATH", "")
                        prd_candidates = (
                            tuple(p.strip() for p in raw_prd.split(",") if p.strip())
                            or DEFAULT_PRD_CANDIDATES
                        )
                        background_tasks.add_task(
                            run_pull_request_automation,
                            data,
                            client=pr_client,
                            prd_candidates=prd_candidates,
                            post_failure_comment=effective_pr_comments,
                        )
                        response["automation"] = "queued"
                return response
            if x_github_event in {
                "installation",
                "installation_repositories",
                "installation_target",
            }:
                installation = data.get("installation")
                install_id = installation.get("id") if isinstance(installation, dict) else None
                return {
                    "status": "accepted",
                    "event": x_github_event,
                    "action": data.get("action"),
                    "installation_id": install_id,
                }
        try:
            payload = GitHubWebhookPayload.model_validate(data)
            root = Path(payload.repo_root).resolve()
            if allowed_workspace_root is not None and not root.is_relative_to(
                allowed_workspace_root.resolve()
            ):
                raise PermissionError("Repository root outside allowed workspace")
            repo_map = cache.get_or_index(root)
            return compute_pr_impact(
                payload.prd_markdown,
                payload.diff_text,
                repo_map,
                prd_path=payload.prd_path,
                org_id=payload.org_id,
            )
        except ValidationError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except PermissionError as exc:
            raise HTTPException(status_code=401, detail=str(exc)) from exc

    @fastapi_app.post("/v1/webhooks/linear", response_model=None)
    async def linear_webhook(
        request: WebhookRequest,
        linear_signature: str = Header(default="", alias="Linear-Signature"),
        linear_delivery: str = Header(default="", alias="Linear-Delivery"),
    ) -> TicketSyncReport | dict[str, Any]:
        payload_body = await _read_bounded_webhook_body(request)
        secret = (
            linear_webhook_secret
            if linear_webhook_secret is not None
            else os.environ.get("ATTESTLINE_LINEAR_WEBHOOK_SECRET", "")
        )
        if not verify_linear_signature(payload_body, linear_signature, secret):
            _audit("webhook_signature_invalid", provider="linear")
            raise HTTPException(status_code=401, detail="Invalid Linear webhook signature")
        if (dup := _check_duplicate_delivery("linear", linear_delivery)) is not None:
            return dup
        data, root = _parse_webhook_dict_and_repo(
            payload_body,
            request.headers.get("content-type", ""),
            allowed_workspace_root,
        )
        parsed = parse_linear_webhook_issue(data)
        if parsed is None:
            return {"status": "ignored", "event_type": data.get("type")}
        ticket_id, title, description = parsed
        repo_map = cache.get_or_index(root)
        return audit_ticket_against_repo(
            ticket_id,
            title,
            description,
            repo_map,
            provider="linear",
            repo_root=root,
        )

    @fastapi_app.post("/v1/webhooks/jira", response_model=None)
    async def jira_webhook(
        request: WebhookRequest,
        x_hub_signature: str = Header(default="", alias="X-Hub-Signature"),
        authorization: str = Header(default="", alias="Authorization"),
        x_attestline_token: str = Header(default="", alias="X-Attestline-Token"),
        x_atlassian_webhook_identifier: str = Header(
            default="", alias="X-Atlassian-Webhook-Identifier"
        ),
    ) -> TicketSyncReport | dict[str, Any]:
        payload_body = await _read_bounded_webhook_body(request)
        jira_secret = (
            jira_webhook_secret
            if jira_webhook_secret is not None
            else os.environ.get("ATTESTLINE_JIRA_WEBHOOK_SECRET", "")
        )
        if jira_secret:
            if not verify_jira_signature(payload_body, x_hub_signature, jira_secret):
                _audit("webhook_signature_invalid", provider="jira")
                raise HTTPException(status_code=401, detail="Invalid Jira webhook signature")
        else:
            _require_auth(api_token, authorization, x_attestline_token, org_registry)
        if (dup := _check_duplicate_delivery("jira", x_atlassian_webhook_identifier)) is not None:
            return dup
        data, root = _parse_webhook_dict_and_repo(
            payload_body,
            request.headers.get("content-type", ""),
            allowed_workspace_root,
        )
        parsed = parse_jira_webhook_issue(data)
        if parsed is None:
            return {"status": "ignored", "webhook_event": data.get("webhookEvent")}
        ticket_id, title, description = parsed
        repo_map = cache.get_or_index(root)
        return audit_ticket_against_repo(
            ticket_id,
            title,
            description,
            repo_map,
            provider="jira",
            repo_root=root,
        )

    # --- Billing ---------------------------------------------------------
    # Plan catalog + Stripe scaffold (M57). Checkout and webhooks fail
    # closed until ATTESTLINE_STRIPE_* env config exists — the catalog is
    # honest about which tiers are "planned" vs purchasable.

    @fastapi_app.get("/v1/billing/plans")
    def billing_plans_endpoint() -> dict[str, Any]:
        return {"plans": [p.model_dump(mode="json") for p in list_plans()]}

    @fastapi_app.get("/v1/billing/summary", response_model=BillingSummary)
    def billing_summary_endpoint(
        org_id: str | None = None,
        authorization: str = Header(default="", alias="Authorization"),
        x_attestline_token: str = Header(default="", alias="X-Attestline-Token"),
    ) -> BillingSummary:
        resolved = _artifact_auth(authorization, x_attestline_token)
        registry = _require_org_registry(org_registry)
        org = registry.get_org(_artifact_org(resolved, org_id))
        if org is None:
            raise HTTPException(status_code=404, detail="Org not found")
        return billing_summary(org)

    @fastapi_app.post("/v1/billing/checkout", response_model=BillingCheckoutResponse)
    def billing_checkout_endpoint(
        payload: BillingCheckoutRequest,
        authorization: str = Header(default="", alias="Authorization"),
        x_attestline_token: str = Header(default="", alias="X-Attestline-Token"),
    ) -> BillingCheckoutResponse:
        registry = _require_org_registry(org_registry)
        target_org = _artifact_org(
            _artifact_auth(authorization, x_attestline_token), payload.org_id
        )
        # Plan changes are billing policy — deployment admin or org-admin key.
        _require_org_admin(target_org, api_token, authorization, x_attestline_token, registry)
        if stripe_secret_key() is None:
            raise HTTPException(
                status_code=503,
                detail="Billing is not configured on this deployment",
            )
        try:
            plan = get_plan(payload.plan_id)
        except BillingError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        if plan.billing_status != "active" or stripe_price_id(plan.id) is None:
            raise HTTPException(
                status_code=503,
                detail=(
                    f"Plan {plan.id!r} is not purchasable on this "
                    "deployment (planned tier or no Stripe price configured)"
                ),
            )
        org = registry.get_org(target_org)
        if org is None:
            raise HTTPException(status_code=404, detail="Org not found")
        try:
            url = create_checkout_session(
                plan.id,
                target_org,
                success_url=payload.success_url,
                cancel_url=payload.cancel_url,
                customer_id=org.stripe_customer_id or None,
            )
        except BillingError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        _audit(
            "billing_checkout_created",
            org_id=target_org,
            plan_id=plan.id,
        )
        return BillingCheckoutResponse(checkout_url=url)

    @fastapi_app.post("/v1/billing/webhook", response_model=BillingWebhookResponse)
    async def billing_webhook_endpoint(
        request: WebhookRequest,
        stripe_signature: str = Header(default="", alias="Stripe-Signature"),
    ) -> BillingWebhookResponse:
        secret = stripe_webhook_secret()
        if secret is None:
            raise HTTPException(
                status_code=503,
                detail="Billing webhooks are not configured",
            )
        payload_body = await _read_bounded_webhook_body(request)
        if not verify_stripe_signature(payload_body, stripe_signature, secret):
            _audit("billing_webhook_signature_invalid")
            raise HTTPException(status_code=400, detail="Invalid Stripe signature")
        try:
            event = json.loads(payload_body)
        except json.JSONDecodeError as exc:
            raise HTTPException(status_code=400, detail="Invalid JSON") from exc
        registry = _require_org_registry(org_registry)
        try:
            org_id = handle_stripe_event(event, registry)
        except BillingError as exc:
            detail = str(exc)
            status = 404 if "does not exist" in detail else 400
            raise HTTPException(status_code=status, detail=detail) from exc
        _audit(
            "billing_webhook_processed",
            org_id=org_id,
            event_type=str(event.get("type", "")),
        )
        return BillingWebhookResponse(received=True, org_id=org_id)

    @fastapi_app.post("/v1/billing/portal", response_model=BillingPortalResponse)
    def billing_portal_endpoint(
        payload: BillingPortalRequest,
        authorization: str = Header(default="", alias="Authorization"),
        x_attestline_token: str = Header(default="", alias="X-Attestline-Token"),
    ) -> BillingPortalResponse:
        registry = _require_org_registry(org_registry)
        target_org = _artifact_org(
            _artifact_auth(authorization, x_attestline_token), payload.org_id
        )
        _require_org_admin(target_org, api_token, authorization, x_attestline_token, registry)
        if stripe_secret_key() is None:
            raise HTTPException(
                status_code=503,
                detail="Billing is not configured on this deployment",
            )
        org = registry.get_org(target_org)
        if org is None:
            raise HTTPException(status_code=404, detail="Org not found")
        if not payload.return_url.startswith("https://"):
            raise HTTPException(
                status_code=400,
                detail="return_url must be an absolute https:// URL",
            )
        try:
            url = create_portal_session(org.stripe_customer_id, return_url=payload.return_url)
        except BillingError as exc:
            status = 409 if "no Stripe customer" in str(exc) else 502
            raise HTTPException(status_code=status, detail=str(exc)) from exc
        _audit("billing_portal_created", org_id=target_org)
        return BillingPortalResponse(portal_url=url)

    def _billing_subscription_action(
        target_org: str,
        registry: OrgStore,
        *,
        cancel: bool,
    ) -> BillingSubscriptionResponse:
        org = registry.get_org(target_org)
        if org is None:
            raise HTTPException(status_code=404, detail="Org not found")
        if stripe_secret_key() is None:
            raise HTTPException(
                status_code=503,
                detail="Billing is not configured on this deployment",
            )
        if not org.stripe_subscription_id:
            raise HTTPException(
                status_code=409,
                detail="Org has no Stripe subscription to update",
            )
        try:
            sub = set_cancel_at_period_end(org.stripe_subscription_id, cancel)
        except BillingError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        confirmed = sub.get("cancel_at_period_end")
        _audit(
            "billing_subscription_updated",
            org_id=target_org,
            cancel_at_period_end=bool(confirmed),
        )
        return BillingSubscriptionResponse(
            subscription_id=org.stripe_subscription_id,
            cancel_at_period_end=(bool(confirmed) if isinstance(confirmed, bool) else cancel),
        )

    @fastapi_app.post(
        "/v1/billing/cancel",
        response_model=BillingSubscriptionResponse,
    )
    def billing_cancel_endpoint(
        payload: BillingSubscriptionRequest,
        authorization: str = Header(default="", alias="Authorization"),
        x_attestline_token: str = Header(default="", alias="X-Attestline-Token"),
    ) -> BillingSubscriptionResponse:
        registry = _require_org_registry(org_registry)
        target_org = _artifact_org(
            _artifact_auth(authorization, x_attestline_token), payload.org_id
        )
        _require_org_admin(target_org, api_token, authorization, x_attestline_token, registry)
        return _billing_subscription_action(target_org, registry, cancel=True)

    @fastapi_app.post(
        "/v1/billing/resume",
        response_model=BillingSubscriptionResponse,
    )
    def billing_resume_endpoint(
        payload: BillingSubscriptionRequest,
        authorization: str = Header(default="", alias="Authorization"),
        x_attestline_token: str = Header(default="", alias="X-Attestline-Token"),
    ) -> BillingSubscriptionResponse:
        registry = _require_org_registry(org_registry)
        target_org = _artifact_org(
            _artifact_auth(authorization, x_attestline_token), payload.org_id
        )
        _require_org_admin(target_org, api_token, authorization, x_attestline_token, registry)
        return _billing_subscription_action(target_org, registry, cancel=False)

    return fastapi_app


app = create_app()


def _is_loopback_host(host: str) -> bool:
    return host.strip().lower() in {"127.0.0.1", "localhost", "::1"}


def run_server(host: str = "127.0.0.1", port: int = 8000) -> None:
    """Start the Attestline FastAPI server using uvicorn."""
    if not _is_loopback_host(host) and not os.environ.get("ATTESTLINE_API_TOKEN", "").strip():
        raise ValueError(
            f"Refusing to bind non-loopback host '{host}' without ATTESTLINE_API_TOKEN set. "
            "Set ATTESTLINE_API_TOKEN or bind to 127.0.0.1."
        )
    raw_concurrency = os.environ.get("WEB_CONCURRENCY", "").strip()
    workers = 1
    if raw_concurrency:
        try:
            workers = int(raw_concurrency)
        except ValueError as exc:
            raise ValueError(
                f"Invalid WEB_CONCURRENCY value '{raw_concurrency}': must be a positive integer."
            ) from exc
        if workers <= 0:
            raise ValueError(
                f"Invalid WEB_CONCURRENCY value '{raw_concurrency}': must be a positive integer."
            )
    try:
        uvicorn_module: Any = importlib.import_module("uvicorn")
    except ModuleNotFoundError as exc:
        raise RuntimeError(
            "uvicorn is required to run the server. Install with: pip install 'attestline[server]'"
        ) from exc
    if workers > 1:
        org_backend = os.environ.get(ENV_ORG_BACKEND, "").strip().lower()
        if os.environ.get("ATTESTLINE_ORG_STORE", "").strip() and org_backend not in {
            "sqlite",
            "postgres",
        }:
            raise ValueError(
                "Refusing to start with WEB_CONCURRENCY>1 while ATTESTLINE_ORG_STORE uses "
                "the file backend: it is single-writer and worker processes would clobber "
                "each other's updates. Set ATTESTLINE_ORG_BACKEND=sqlite or "
                "ATTESTLINE_ORG_BACKEND=postgres for multi-worker deployments, "
                "or run one worker per node."
            )
        logger.warning(
            "WEB_CONCURRENCY>1: rate limiting, index cache, and webhook deduplication are "
            "per-process — limits and dedup apply per worker, not per deployment."
        )
        uvicorn_module.run("api.server:app", host=host, port=port, workers=workers)
    else:
        uvicorn_module.run(app, host=host, port=port)
