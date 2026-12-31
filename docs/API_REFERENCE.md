# Attestline API & MCP Reference

This document describes the HTTP API exposed by [api/server.py](../api/server.py) and the JSON-RPC stdio tools exposed by [src/attestline/mcp_server.py](../src/attestline/mcp_server.py).

## Authentication

### Bearer & Token Header Authentication

When `ATTESTLINE_API_TOKEN` is configured, protected `/v1/*` endpoints require a valid token passed via either header (compared using constant-time `hmac.compare_digest`):

- `Authorization: Bearer <ATTESTLINE_API_TOKEN>`
- `X-Attestline-Token: <ATTESTLINE_API_TOKEN>`

When `ATTESTLINE_ORG_STORE` is configured (or `create_app(org_registry=...)`), per-organization API keys (`alk_...`, issued via `attestline orgs`) authenticate the same way — either header — and bind the resolved `org_id` to the request. `GET /v1/whoami` reports which credential resolved (`admin`, `org-key` + `org_id` + `role`, `sso`, or `open`). Org keys are stored as SHA-256 hashes; `attestline orgs` prints the plaintext once at issue time.

Org keys carry a `role` (`admin`/`member`, default `member`; `orgs create` issues the org's first key as `admin`). An `admin` org key may issue and revoke keys *for its own org* via `POST /v1/orgs/{id}/keys` and `POST /v1/orgs/{id}/keys/{key_id}/revoke`; `member` keys are read-only (`GET /v1/orgs/me`, scoped `GET /v1/audit-log`). All org keys get `403 Forbidden` on deployment-level endpoints (`POST /v1/cache/clear`, all `/v1/github-app/*` routes, `GET`/`POST`/`DELETE /v1/orgs`, `PUT /v1/orgs/{id}/roots`, `PUT /v1/orgs/{id}/github-orgs`, `PUT /v1/orgs/{id}/quota`) — those are admin-only. Rate limits bucket per-tenant (`org:<org_id>`) when an org credential resolves, otherwise per-IP; the repository index cache is likewise namespaced per org, and repo access is limited to admin-registered `workspace_roots` (`attestline orgs add-root`; an org with no roots gets `403` on repo-touching endpoints).

Every authenticated request meters against the org: `Org.usage_count`/`usage_period` (`YYYY-MM`, UTC) increment on each resolved org key (`resolve_key`) and each `als_` session request, resetting on the first use of a new month. When `monthly_request_quota > 0`, the first request past the quota gets `429 Monthly request quota exceeded` with a `Retry-After` header giving seconds until the next UTC-month rollover; `quota_exceeded` is audited. Deployment-admin requests never meter. `OrgView` reports all three fields.

When `ATTESTLINE_GITHUB_OAUTH_CLIENT_ID`/`SECRET` are configured, GitHub OAuth sign-in mints `als_` session tokens — signed, TTL-bound (`ATTESTLINE_SSO_TTL_HOURS`, default 12), single-org credentials with `member` role. They authenticate the same way and resolve to the org whose `github_orgs` allowlist matched the user's GitHub-org membership; `whoami` reports `auth: "sso"` with the GitHub `subject`. The flow: `GET /v1/auth/github/authorize` → GitHub → `/v1/auth/github/callback` redirects to the UI with `#sso_token=…` (or `#sso_pre=…` resolved by `POST /v1/auth/github/select` when membership maps to several orgs).

### Webhook HMAC Signatures

Incoming webhook endpoints verify request bodies using HMAC-SHA256 signatures and deduplicate replayed deliveries:

| Endpoint | Signature Header | Secret Environment Variable | Delivery Deduplication Header |
|:---|:---|:---|:---|
| `POST /v1/webhooks/github` | `X-Hub-Signature-256` | `ATTESTLINE_WEBHOOK_SECRET` | `X-GitHub-Delivery` |
| `POST /v1/webhooks/linear` | `Linear-Signature` | `ATTESTLINE_LINEAR_WEBHOOK_SECRET` | `Linear-Delivery` |
| `POST /v1/webhooks/jira` | `X-Hub-Signature` | `ATTESTLINE_JIRA_WEBHOOK_SECRET` (falls back to `ATTESTLINE_API_TOKEN` Bearer/header auth when unset) | `X-Atlassian-Webhook-Identifier` |

## Standard Error Codes

| Status Code | Meaning | Typical Cause |
|:---|:---|:---|
| `401 Unauthorized` | Authentication failed | Missing/invalid `ATTESTLINE_API_TOKEN` or invalid webhook HMAC signature |
| `403 Forbidden` | Workspace boundary violation | `repo_root` resolves outside `allowed_workspace_root` |
| `404 Not Found` | Resource missing | `repo_root` directory does not exist |
| `413 Content Too Large` | Payload limit exceeded | Request or webhook body exceeds `2MB` (`2_097_152` bytes) |
| `422 Unprocessable Entity` | Validation or decoding error | Invalid JSON/form payload, Pydantic validation failure, or invalid publish request |
| `429 Too Many Requests` | Rate limit exceeded | Exceeded `ATTESTLINE_RATE_LIMIT_PER_MIN` (includes `Retry-After: 60`; `/health` and `/readyz` exempt) |
| `502 Bad Gateway` | Upstream publish failure | Downstream GitHub, Linear, or Jira API error (`RuntimeError` / `OSError`) |

## Security & Observability Response Headers

All HTTP responses include the following headers from `request_context_middleware`:

- `X-Request-ID`: Echoes incoming `X-Request-ID` or generates a UUIDv4 correlation ID.
- `X-Process-Time-Ms`: Request processing duration in milliseconds.
- `X-Content-Type-Options: nosniff`
- `X-Frame-Options: DENY`
- `Referrer-Policy: no-referrer`

## HTTP Endpoints

| Method | Path | Auth | Description | Response Type |
|:---|:---|:---|:---|:---|
| `GET` | `/health` | None | Liveness probe (`{"status": "ok"}`) | `application/json` |
| `GET` | `/readyz` | None | Readiness probe reporting `cached_repos` (and `org_store` health when `ATTESTLINE_ORG_STORE` is set); returns 503 while a configured dependency is unreadable | `application/json` |
| `GET` | `/v1/whoami` | Token | Resolve the presented credential (`admin`, `org-key` + `org_id` + `role`, `sso` + `subject`, or `open` when no auth is configured); `expires_at` is epoch seconds for `sso`, `null` otherwise | `application/json` |
| `GET` | `/v1/auth/status` | None | Report whether GitHub SSO is configured, plus the `authorize_url` the UI links to | `SSOStatusResponse` (JSON) |
| `GET` | `/v1/auth/github/authorize` | None | 302 to GitHub OAuth with a signed, freshness-bound `state` + browser-binding cookie | 302 redirect |
| `GET` | `/v1/auth/github/callback` | None | OAuth redirect target — exchanges the code, maps `/user/orgs` membership to `github_orgs` allowlists, and 302s to the UI with `#sso_token=` / `#sso_pre=` / `#sso_error=` | 302 redirect |
| `POST` | `/v1/auth/github/select` | None | Resolve an `alpre_` pre-session into an `als_` session for a chosen org | `SSOSessionResponse` (JSON) |
| `GET` | `/metrics` | Admin | Prometheus counters/gauges (`attestline_http_requests_total`, `attestline_http_errors_total`, `attestline_rate_limited_total`, `attestline_webhook_duplicates_total`, `attestline_repo_cache_entries`, `attestline_repo_cache_hits_total`, `attestline_repo_cache_misses_total`) | `text/plain; version=0.0.4` |
| `POST` | `/v1/drift/audit` | Token | Audit PRD markdown against indexed repository contracts | `DriftReport` (JSON) |
| `POST` | `/v1/fix-prd` | Token | Repair stale citations/field types in PRD markdown — dry-run by default (`apply: false` returns `updated_markdown` + fix counts, writes nothing); `apply: true` writes the result to `prd_path` under `repo_root` (path must stay inside the root, 422 otherwise) | `FixPrdResult` (JSON) |
| `POST` | `/v1/federate` | Token | Merge up to 16 `alias → repo_root` repos into one alias-prefixed `RepoMap` (aliases are path-safe citation prefixes; every root tenancy-checked — one out-of-scope root → 403); optional `prd_markdown` drift-audits the merged map | `FederateResponse` (`repo_map` + optional `drift_report`) |
| `POST` | `/v1/summarize` | Token | Summarize a drift audit into a PM-facing narrative (`offline: true` forces the deterministic template) | `PMDriftSummary` (JSON) |
| `POST` | `/v1/semantic-audit` | Token | Judge each normative spec claim against bounded code evidence with repo-verified `file:line` citations (`offline: true` forces deterministic claims+evidence mode) | `SemanticDriftReport` (JSON) |
| `POST` | `/v1/tickets/audit` | Token | Audit a Linear or Jira ticket against repository contracts | `TicketSyncReport` (JSON) |
| `POST` | `/v1/checklist` | Token | Generate a codebase-cited edge-case checklist | `EdgeCaseChecklist` (JSON) |
| `POST` | `/v1/canvas` | Token | Render an interactive split-pane HTML spec canvas | `text/html` |
| `POST` | `/v1/release-notes` | Token | Synthesize diff-grounded release notes and PRD scope coverage | `ReleaseNotesReport` (JSON) |
| `POST` | `/v1/scope-coverage` | Token | Per-contract PRD coverage of indexed repo contracts (models, routes, telemetry, ADRs) | `ScopeCoverageDetail` (JSON) |
| `POST` | `/v1/agent/run` | Token | Run an agentic workflow (`release-check` or `spec-review`) — ordered steps with per-step status plus a deterministic PM verdict | `AgentRunResult` (JSON) |
| `POST` | `/v1/flags/audit` | Token | Audit PRD feature-flag declarations and rollout/rollback readiness | `FlagAuditReport` (JSON; `flags` carries per-call-site rows — `flag_key`, `provider`, `citation`, `declared_in_prd`) |
| `POST` | `/v1/telemetry/verify` | Token | Verify observed runtime telemetry samples against indexed contracts (body: `events` XOR `source` + `limit`) | `TelemetryVerificationReport` (JSON) |
| `POST` | `/v1/telemetry/audit` | Token | Static-index telemetry audit — PRD `` `telemetry:` `` declarations vs indexed emitters, per-event `aligned`/`mismatch`/`missing`/`undocumented` rows with citations | `TelemetryAuditReport` (JSON) |
| `POST` | `/v1/index` | Token | Index a repository into a `RepoMap` (models, routes, telemetry, ADRs, indexed files) | `RepoMap` (JSON) |
| `GET` | `/v1/repo/file` | Token | Read a UTF-8 text file inside an authorized repo root (`repo_root`, `path` query params); rejects traversal outside the root, >256KB files, and non-UTF-8 content | `{path, repo_root, content}` (JSON) |
| `GET` | `/v1/github-app/manifest` | Token | Build a GitHub App creation manifest (`webhook_url` required) | manifest JSON |
| `POST` | `/v1/github-app/manifest/conversions` | Token | Exchange an app-manifest `code` for app credentials | `GitHubAppCredentials` (JSON, sensitive) |
| `POST` | `/v1/github-app/installations/{installation_id}/token` | Token | Mint an installation access token (requires `attestline[github-app]` + app env config) | `GitHubInstallationToken` (JSON) |
| `GET` | `/v1/dashboard` | Token | Compute organization alignment summary (`repo_root`, `prd_path` query params) | `OrgDashboardSummary` (JSON) |
| `GET` | `/v1/publish/providers` | Token | Report which publish providers have credentials configured | `PublishProvidersResponse` (JSON) |
| `POST` | `/v1/publish` | Token | Publish a comment to a GitHub PR, Linear issue, or Jira issue | `PublishResult` (JSON) |
| `POST` | `/v1/cache/clear` | Token | Clear all cached repository index entries | `application/json` |
| `GET` | `/v1/orgs` | Admin | List all organizations (key material is never serialized — `key_id`/`label`/`role`/`revoked` only) | `OrgListResponse` (JSON) |
| `POST` | `/v1/orgs` | Admin | Create an org; returns the initial `admin`-role `alk_` key exactly once | `OrgCreateResponse` (JSON, sensitive) |
| `POST` | `/v1/signup` | None (public) | Self-serve org creation — same response as `POST /v1/orgs` but unauthenticated; throttled to 5/hour per client IP (429 + `Retry-After`), audit-logged as `org_signup`; requires an org registry and returns 404 when `ATTESTLINE_SIGNUP_ENABLED=0` | `OrgCreateResponse` (JSON, sensitive) |
| `GET` | `/v1/orgs/me` | Org key / SSO | The presenting org credential's own org view (read-only for `member`) | `OrgView` (JSON) |
| `POST` | `/v1/orgs/{id}/keys` | Org admin | Issue a key for the org (`label`, `role` — org-admin keys only for their own org) | `OrgKeyIssueResponse` (JSON, sensitive) |
| `POST` | `/v1/orgs/{id}/keys/{key_id}/revoke` | Org admin | Revoke a key on the org | `OrgView` (JSON) |
| `POST` | `/v1/orgs/{id}/roots/remove` | Org admin or deployment admin | Disconnect one workspace root — narrowing only, so org-admin keys may call it (`PUT /roots` remains the sole grant path); purges the org's cached indexes under the root | `OrgView` (JSON) |
| `PUT` | `/v1/orgs/{id}/roots` | Admin | Atomically replace the org's workspace-root list (the tenant boundary) | `OrgView` (JSON) |
| `PUT` | `/v1/orgs/{id}/github-orgs` | Admin | Atomically replace the org's GitHub-org SSO allowlist | `OrgView` (JSON) |
| `PUT` | `/v1/orgs/{id}/quota` | Admin | Set the org's monthly metered-request quota (`0` = unlimited) | `OrgView` (JSON) |
| `DELETE` | `/v1/orgs/{id}` | Admin | Dissolve the org: retires every key immediately and clears its cached indexes. `409` while the org owns artifacts/field defs unless `?purge=true`, which deletes them all (the tenant-offboarding/erasure path). Audit events: `org_dissolved`, `org_deleted` | 204 |
| `GET` | `/v1/billing/plans` | Public | Plan catalog — `community` free, `team` $29/mo self-serve, `enterprise` custom via sales | JSON |
| `GET` | `/v1/billing/summary` | Token | Org billing view — plan, Stripe subscription status, cancel-at-period-end flag, Stripe linkage, current-period metered usage vs plan quota | `BillingSummary` (JSON) |
| `POST` | `/v1/billing/checkout` | Org admin | Create a Stripe Checkout session (`plan_id`, `success_url`, `cancel_url`); reuses the org's existing Stripe customer; 503 until `ATTESTLINE_STRIPE_*` env configured; planned tiers rejected | `BillingCheckoutResponse` (JSON) |
| `POST` | `/v1/billing/portal` | Org admin | Create a Stripe Billing Portal session (`return_url` must be https); 409 when the org has no Stripe customer yet | `BillingPortalResponse` (JSON) |
| `POST` | `/v1/billing/cancel` | Org admin | Schedule subscription cancellation at period end; 409 without a Stripe subscription; the `customer.subscription.updated` webhook mirrors the confirmed flag | `BillingSubscriptionResponse` (JSON) |
| `POST` | `/v1/billing/resume` | Org admin | Withdraw a pending period-end cancellation | `BillingSubscriptionResponse` (JSON) |
| `POST` | `/v1/billing/webhook` | Stripe | `Stripe-Signature`-verified webhook; applies `checkout.session.completed` (plan intent + Stripe linkage) and `customer.subscription.created/updated/deleted` (authoritative plan/status/cancel flag — non-entitled statuses downgrade to `community`); 503 until `ATTESTLINE_STRIPE_WEBHOOK_SECRET` set | `BillingWebhookResponse` (JSON) |
| `GET` | `/v1/prd/draft` | Token | Draft PRD markdown from the org artifact graph — per-kind sections with verified/inferred evidence citations; `product`/`org_id` filters, `use_llm` adds an LLM executive summary (deterministic fallback) | `PRDDraft` (JSON) |
| `GET` | `/v1/roadmap` | Token | Roadmap view — `roadmap_item` artifacts grouped by horizon (`now`/`next`/`later`/`unscheduled`), each with bound `release` + resolved `requirement` targets, RICE score/missing factors, and verified-link counts; `product`/`org_id` filters | `RoadmapView` (JSON) |
| `GET` | `/v1/onboarding` | Token | Onboarding checklist — nine funnel steps evaluated against stored artifacts; done steps carry the satisfying `artifact_id`, `next_step`/`next_command` point at the first gap | `OnboardingStatus` (JSON) |
| `GET` | `/v1/artifacts` | Token | List the caller's org artifacts (`kind`, `product` filters; admin may pass `org_id`) — requires `ATTESTLINE_ARTIFACT_STORE`/backend env or an org registry | `ArtifactListResponse` (JSON) |
| `POST` | `/v1/artifacts` | Token | Create an artifact (`kind`, `title`, `body`, `product`, `attrs`, `links`; admin-only `org_id` field) | `ArtifactView` (JSON) |
| `POST` | `/v1/artifacts/ingest` | Token | Batch-parse feedback (`format`: markdown/text/json/csv, `content`, `product`, optional `attrs` defaults merged under each item's attrs — satisfies org-wide required field defs; item attrs win) into `source` artifacts; whole batch validated before any write, 422 on parse or field-contract failure | `ArtifactIngestResponse` (JSON) |
| `GET` | `/v1/artifacts/{id}` | Token | One artifact with its evidence links (org-scoped) | `ArtifactView` (JSON) |
| `GET` | `/v1/artifacts/{id}/score` | Token | RICE score from declared attrs — `score: null` + `missing` when factors are absent | `PriorityScore` (JSON) |
| `GET` | `/v1/artifacts/{id}/freshness` | Token | Re-validate every evidence link against current state — per-link `verified`/`stale`/`inferred`/`unverifiable`/`unknown` + counts; `repo_root` query param enables contract/telemetry re-checks (org-root boundary enforced) | `ArtifactFreshnessResponse` (JSON) |
| `GET` | `/v1/artifacts/{id}/experiment` | Token | Verify an experiment's declared `flag_key`/`metrics` — flag call sites + indexed telemetry → `bound`/`partial`/`unbound`/`unknown`; `repo_root` required for verification (org-root boundary) | `ExperimentReportResponse` (JSON) |
| `GET` | `/v1/artifacts/{id}/readiness` | Token | Release-readiness verdict for a scoping artifact — linked requirements scored `ready`/`at_risk`/`no_evidence` from fresh link checks + RICE; overall `ready`/`at_risk`/`not_ready`/`no_scope`; `repo_root` recommended for contract/telemetry freshness | `ReadinessReportResponse` (JSON) |
| `GET` | `/v1/artifacts/decisions` | Token | Decision log — all `decision` artifacts with resolved status + supersession fields, split into `current`/`historical` + status `counts`; `org_id`/`product` filters | `DecisionLogResponse` (JSON) |
| `POST` | `/v1/artifacts/decisions/supersede` | Token | Supersede a decision — old gets `status=superseded` + `superseded_by` link, new gets `accepted` if proposed; guards: no self/cycle/already-superseded, same-org `decision` kinds only | `DecisionSupersedeResponse` (JSON) |
| `POST` | `/v1/artifacts/{id}/handoff` | Token | Hand a `requirement` artifact to Keelway as a gated MCP task — body `{tool?, arguments?, org_id?}`; gateway from `ATTESTLINE_KEELWAY_URL`/`_TOKEN` (503 unconfigured); returns status `dispatched`/`approval_denied`/`policy_denied`/`budget_exceeded`/`gateway_error`/`unreachable` + `trace_id` for tape correlation | `HandoffResponse` (JSON) |
| `GET` | `/v1/artifacts/scores` | Token | Scored leaderboard (`kind`/`product` filters), computable-first | `ArtifactScoresResponse` (JSON) |
| `PATCH` | `/v1/artifacts/{id}` | Token | Update `title`/`body`/`product`/`attrs` | `ArtifactView` (JSON) |
| `DELETE` | `/v1/artifacts/{id}` | Token | Delete an artifact (links cascade) | 204 |
| `POST` | `/v1/artifacts/{id}/links` | Token | Add an evidence link (`kind`, `ref`, `note`); `verify: true` + `repo_root` resolves the ref against the repo index / org store and stamps `verified_at` (422 on failure — nothing stored; `external` refs unverifiable); re-adding the same `(kind, ref)` dedupes | `ArtifactView` (JSON) |
| `DELETE` | `/v1/artifacts/{id}/links/{kind}/{ref}` | Token | Remove an evidence link | `ArtifactView` (JSON) |
| `GET` | `/v1/fields` | Token | List custom field definitions (`product` filter; org-scoped) | `FieldListResponse` (JSON) |
| `PUT` | `/v1/fields/{key}` | Org admin | Upsert a field definition (`product` query param scopes it; body: `label`, `field_type`, `options`, `required`, `description`); 422 on invalid definition | `FieldDefinitionView` (JSON) |
| `DELETE` | `/v1/fields/{key}` | Org admin | Delete a field definition (`product` query param; 404 when absent) | 204 |
| `GET` | `/v1/audit-log` | Token | Read persisted security events (`event`, `org_id`, `since`, `limit` filters); org credentials are scoped to their own events; requires `ATTESTLINE_AUDIT_LOG` | `AuditLogResponse` (JSON) |
| `GET` | `/v1/audit-runs` | Token | Read persisted drift-audit run summaries, newest first (`limit` filter); org credentials are scoped to their own runs; requires `ATTESTLINE_RUN_HISTORY` — `/v1/drift/audit` appends a record per run | `AuditRunsResponse` (JSON) |
| `POST` | `/v1/webhooks/github` | HMAC | Handle GitHub webhook events (`ping`, `pull_request`, `merge_group`, `check_run`, installation lifecycle, or `PRImpactReport` audit). When a `GitHubAppAuth` is configured, eligible events queue a background drift audit that posts a check run via the installation token; failures also upsert a marker comment on the PR (`ATTESTLINE_GITHUB_APP_AUTO_RUN=0` / `ATTESTLINE_GITHUB_APP_PR_COMMENTS=0` to disable) | `PRImpactReport` / JSON |
| `POST` | `/v1/webhooks/linear` | HMAC | Handle Linear issue webhooks and return a `TicketSyncReport` | `TicketSyncReport` / JSON |
| `POST` | `/v1/webhooks/jira` | HMAC / Token | Handle Jira issue webhooks and return a `TicketSyncReport` | `TicketSyncReport` / JSON |

## MCP Stdio Server Tools

Start the MCP server via `attestline mcp` (configured in [.mcp.json](../.mcp.json)). It communicates over JSON-RPC 2.0 stdio and exposes the following 8 tools:

| Tool | Required Arguments | Optional Arguments | Description |
|:---|:---|:---|:---|
| `attestline_index` | `repo_root` | — | Index a repository's models, routes, telemetry events, and ADRs into a `RepoMap`. |
| `attestline_drift` | `repo_root`, `prd_markdown` | `prd_path` | Check a PRD markdown specification for drift against the indexed codebase. |
| `attestline_checklist` | `repo_root` | `prd_markdown` | Generate a codebase-cited edge-case and QA checklist from an indexed repository. |
| `attestline_ticket_sync` | `repo_root`, `ticket_id`, `title`, `description` | `provider` (`linear` \| `jira`) | Audit a Linear or Jira ticket against the indexed codebase. |
| `attestline_release_notes` | `repo_root`, `prd_markdown`, `diff_text` | `prd_path`, `version` | Generate release notes and PRD scope coverage from a unified git diff. |
| `attestline_flags` | `prd_markdown` | `repo_root` | Audit PRD feature-flag declarations and rollout/rollback readiness. |
| `attestline_semantic_audit` | `repo_root`, `prd_markdown` | `prd_path` | Judge each normative spec claim against bounded code evidence with repo-verified `file:line` citations (LLM when configured, deterministic otherwise). |
| `attestline_telemetry_verify` | `events` | `repo_root` | Verify observed runtime telemetry event samples against indexed `TelemetryContract` definitions. |
