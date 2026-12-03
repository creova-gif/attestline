# Changelog

All notable changes to PMCursor are documented in this file.

## [Unreleased]

### Added
- PR Check view (Paper `12O-0`) under the Release nav section + ⌘K: a GitHub-dark check-run preview (`pmcursor / drift-gate`) rendered from the latest `DriftReport` — SUCCESS/FAILURE verdict from real critical/high finding counts, severity-marked finding lines with spec refs and code citations, alignment score vs the 0-blocking gate rule, merge-blocked/passing banner, and status chips. Explicitly labeled a preview; the GitHub Action and `/v1/publish` post the real check run.
- Command palette rebuilt to the Paper `25C-0` layout: `>` prompt input with ⌘K hint, grouped COMMANDS / NAVIGATE / RECENT sections (recent derives from the live drift report — last audit status+score and top findings by severity), real command actions (run drift audit, generate checklist, open release notes), full ↑↓/Enter/Esc keyboard navigation with hover-sync selection, per-item hint text and right-side badges, and a footer with key hints + live result count.
- Integrations Hub view (Paper `1JY-0`) under the Organization rail section + ⌘K: a card grid covering GitHub/Linear/Jira publish-provider status (live `GET /v1/publish/providers`), the MCP stdio server (`pmcursor mcp` with its 8 real tool names), the Cursor/Claude plugin manifests that ship in-repo, org API keys (active count, last-used from `OrgView.keys`), and the HMAC-verified webhook endpoints. Honest states throughout — "not configured" rather than fabricated health, "delivery status not reported" for webhooks, and an add-integration tile that names the connectors that don't exist yet.
- Security & Compliance view rebuilt to the Paper `6EJ-0` posture layout: a three-stage data-handling map (repo → contract index → API), an honest sent/never-sent egress inventory (file contents on demand via `/v1/repo/file` at ≤256KB, env vars and out-of-root files never), an auth & transport checklist grounded in real controls (SHA-256-keyed API keys, webhook HMAC, live GitHub-SSO status from `/v1/sso/status`, org-scoped isolation, TLS), a "what we don't claim" honesty section (no SOC 2 Type II, not a pen-test substitute, indexes ≠ escrow, no regulated-data certs), and links to `docs/THREAT_MODEL.md` + security advisories. The identity block and SSO member table are preserved.
- Multi-Repo federation view rebuilt to the Paper `2QV-0` layout: per-repo summary cards with contract counts and spec-finding counts, a cross-repo contract matrix comparing shared model names field-by-field across aliases (✓ aligned / Δ conflict / — absent cells with citations), conflict cards enumerating cross-repo field type divergences, and a footer stats strip. All derived client-side from the merged `RepoMap` — no backend changes.
- Citation Repair view rebuilt to the Paper `1K0-0` layout: lavender approval banner ("repairs require approval — specs are never modified silently"), per-repair cards pairing each original/proposed spec line with extracted `file:line` citation changes, expandable index evidence fetched via `GET /v1/repo/file`, a session-local audit trail of checks/applies, and the existing dry-run → apply flow unchanged.
- Telemetry Verification rebuilt to the Paper `2DM-0` audit table + new `POST /v1/telemetry/audit`: `audit_telemetry_alignment` compares PRD `` `telemetry:event(props)` `` declarations against every indexed `TelemetryContract`, returning per-event rows (`aligned` / `mismatch` / `missing` / `undocumented`) with citations and missing-property diffs. The view renders the Event/Properties/Observed-at/Source/Status table with expandable source lines via `GET /v1/repo/file`, instrumentation-findings cards, a footer stats strip, and a collapsible runtime-samples section that still uses `POST /v1/telemetry/verify`.
- Feature Flag Verification view rebuilt to the Paper `1VP-0` table: `FlagAuditReport` gains a per-flag `flags` row list (flag key, provider, `file:line` citation, declared-in-PRD status) so `POST /v1/flags/audit` now returns every repo call site, not just aggregate lists. The view renders the Flag/Provider/Observed definition/Spec/Status table with expandable source lines fetched via `GET /v1/repo/file`, open-findings cards for undocumented/missing/rollback gaps, a per-file definition-sources panel, and a footer stats strip.
- Contract Explorer view (Paper `19Q-0`): three-pane browser over the indexed `RepoMap` — facet rail grouped by real contract attributes (models by base class, routes by HTTP method, telemetry by source kind, ADRs by status), kind tabs, grouped contract rows with language/framework chips and `file:line` citations, and a detail pane showing the live file snippet (via `GET /v1/repo/file`), the model schema field table, route request/response models, telemetry properties, or ADR metadata.
- Evidence Inspector view (Paper `OZ-0`) + `GET /v1/repo/file`: walks the latest drift report's findings with j/k navigation — severity chip, spec reference, message, remediation, a PROVENANCE block, and a real line-numbered file viewer that loads the cited `file:line` through the new containment-checked, 256KB-capped repo-file endpoint (path traversal rejected, UTF-8 enforced, org workspace roots enforced).
- Verification History view (Paper `2WG-0`) + persisted audit-run history: `POST /v1/drift/audit` now appends a compact run summary (score, contract/citation/finding counts, status, verifier) to a JSONL store when `PMCURSOR_RUN_HISTORY` is set, and `GET /v1/audit-runs` serves it org-scoped, newest first. The view renders the run table with score-trend arrows, an alignment-trend bar chart with the ≥80 threshold, expandable per-run evidence, and real Markdown/JSON exports of the selected run.
- Release Gate Checklist view (Paper `1ZS-0`): seven explainable gates — specification alignment, citation integrity, critical findings, feature flags, telemetry coverage, edge cases, scope coverage — each evaluated against real audit endpoints on demand, with per-gate evidence and an overall ready/not-ready verdict banner. Drift gates reuse the latest drift audit report; telemetry reports "no samples" honestly when no observed events are supplied.
- Self-serve signup: `POST /v1/signup` creates an org without admin credentials and returns the first `admin`-role `pmk_` key once — throttled to 5/hour per client IP, audit-logged (`org_signup`, `signup_rate_limited`), disable-able via `PMCURSOR_SIGNUP_ENABLED=0`. The workspace Sign-in view gains a "New workspace" form that stores the returned key immediately.
- Workspace **Onboarding** view wired to `GET /v1/onboarding` — the nine-step evidence-chain checklist rendered as a progress bar + per-step cards with the exact `next_command` to run.
- Brand assets from the Paper identity file shipped under `ui/public/brand/` (lockups, symbols, app icon); the landing header now uses the official horizontal lockup SVG.
- Scope Coverage view + `POST /v1/scope-coverage`: per-contract coverage of indexed repo contracts (models, routes, telemetry, ADRs) against the Living PRD, grouped by kind with covered/uncovered marks — Paper `2DO-0` layout. `compute_scope_coverage_detail` returns every contract's status, not just uncovered lists.
- Publish & Share view rebuilt to the Paper `5KP-0` destination board: per-provider cards (GitHub / Linear / Jira) with target inputs, live comment preview, dry-run + publish actions, and a last-result strip. New `GET /v1/publish/providers` reports which providers have credentials configured so the UI can show honest connected/not-configured status.
- Agentic PM workflows: `POST /v1/agent/run` executes named multi-step pipelines over the indexed RepoMap — `release-check` (drift audit → edge-case checklist → scope coverage → PM verdict) and `spec-review` (drift audit → repairable citation/type scan → PM verdict). Every step reports done/failed/skipped so callers can render agent progress; ship recommendation, risks, and suggested edits stay deterministic, LLM narration only when `ANTHROPIC_API_KEY` is configured (`offline: true` forces deterministic). Audit-logged as `agent_workflow_run`. The workspace gains a **PM agent** view (new AGENT rail section + ⌘K entry) with workflow cards, a step list, and a verdict panel.

## [0.5.1] - 2026-12-01

[0.5.1]: https://github.com/creova-gif/pmcursor/compare/v0.5.0...v0.5.1

### Added
- M62: production billing flow — Team plan activated at $29/mo self-serve (Enterprise stays custom via sales); Stripe customer portal (`POST /v1/billing/portal`), period-end cancellation (`POST /v1/billing/cancel`) and resume (`POST /v1/billing/resume`); `customer.subscription.created/updated/deleted` webhooks mirror Stripe's authoritative status onto the org (`plan_status`, `cancel_at_period_end`, customer/subscription ids on all three org stores) and downgrade non-entitled statuses to `community`; plan quotas become real entitlements when billing is configured (explicit org quota still overrides); workspace gains a **Billing** view (plan cards, usage meter, upgrade → Stripe Checkout, manage → portal, cancel/resume with confirm). ADR-043.
- Production deployment: FastAPI service runs serverless on Vercel (`deploy/vercel/`) backed by Neon Postgres (`PMCURSOR_ORG_BACKEND=postgres`), with the Stripe webhook endpoint live and the `pmcursor` package pinned from git.

### Fixed
- Checkout sessions now send `automatic_tax[enabled]=true` + `billing_address_collection=required` so Stripe Tax (Canada GST/HST registered, SaaS tax code default) calculates and collects tax at checkout instead of selling untaxed (#127, #128).

## [0.5.0] - 2026-12-01

[0.5.0]: https://github.com/creova-gif/pmcursor/compare/v0.4.0...v0.5.0

### Added
- M61: repo disconnect — `POST /v1/orgs/{org_id}/roots/remove` lets deployment admin or the org's own admin key revoke one workspace root (narrowing-only; `PUT /roots` stays the sole grant path), purges every cached index under that root for the org scope, and audit-logs `repo_disconnected`. API access view gains a **Connected repositories** card with per-root Disconnect → warning → confirm; members see roots read-only. ADR-042.
- M60: federation endpoint + UI — `POST /v1/federate` merges alias-prefixed `RepoMap`s across up to 16 tenancy-checked repos (aliases validated as path-safe citation prefixes; one out-of-scope root rejects the whole request) and optionally drift-audits the merged map against supplied spec markdown; the workspace gains a **Federation** view (alias=path editor, contract counts, per-repo breakdown, drift verdict). ADR-041.
- M59: citation repair flow — `POST /v1/fix-prd` exposes `fix_prd_markdown` (dry-run default; `apply: true` writes `prd_path` inside the authorized repo root, traversal → 422, audit-logged) and the workspace gains a **Citation repair** view under Verify: check → per-line `-`/`+` proposal preview → apply → buffer sync, with the honest note that repairs verify only on a fresh audit. ADR-040.
- M58: custom fields on artifacts — typed field definitions scoped to `(org, product, key)` (`string`/`number`/`boolean`/`select`, required flag, product-scoped overrides of org-wide defaults) persisted on file/SQLite/Postgres stores. Artifact create/update validate declared attr keys (undeclared keys pass through); required fields enforced at create; violations surface as 422 / CLI exit 2. `GET`/`PUT`/`DELETE /v1/fields` (writes org-admin gated) + `pmcursor artifacts field-list|field-set|field-delete`. ADR-039.
- M57: billing groundwork — plan catalog (`community` active/free, `team`/`enterprise` honestly marked planned with no invented prices), `Org.plan` persisted on file/SQLite/Postgres stores, `pmcursor orgs set-plan`, and a Stripe scaffold: `POST /v1/billing/checkout` (org-admin gated, 503 until `PMCURSOR_STRIPE_*` configured), signature-verified `POST /v1/billing/webhook` applying `checkout.session.completed` plan changes, `GET /v1/billing/plans` + `GET /v1/billing/summary`. Plan quotas are advisory — enforcement stays on the explicit org quota. ADR-038.
- M56: marketing site — `site/` static pages (hero, features, how-it-works, pricing, docs, changelog, compare, FAQ) implementing the Paper-verified spec with honest capability labels, planned-pricing badge, and zero trackers. ADR-037.
- M55: demo workspace — `pmcursor demo [--org-id] [--repo-root] [--json]` seeds a complete evidence chain (9 artifacts, verified links where verification is real, idempotent) and prints the onboarding checklist; handoff stays honestly open at 8/9. ADR-036.
- M54: onboarding checklist — `pmcursor onboard` / `GET /v1/onboarding` compute funnel progress (9 steps: ingest→requirement→link→verify→score→roadmap→release→decision→handoff) from stored artifacts; done steps cite the satisfying artifact id and `next_command` gives the remedy. ADR-035.
- M53: roadmap view — `pmcursor roadmap` / `GET /v1/roadmap` project `roadmap_item` artifacts into a horizon-grouped plan (`now`/`next`/`later`/`unscheduled`), resolving bound `release` artifacts and covered `requirement` targets with RICE scores, missing factors, and verified-link counts. Computed on read; `product` filter; org-key scoping enforced. ADR-034.
- M52: E2E journey test — `tests/test_e2e_journey.py` drives the full evidence chain (ingest → sources → insight → opportunity → requirement → verified contract/telemetry links → score → freshness → experiment binding → release readiness → Keelway handoff → decision log → PRD draft) on both store backends; satisfies the PRODUCT_REQUIREMENTS §6 release-gate criterion. ADR-033.
- M51: Keelway handoff — `pmcursor handoff <req>` / `POST /v1/artifacts/{id}/handoff` package a requirement artifact (evidence links included) as an MCP `tools/call` through a Keelway gateway; outcomes (`dispatched`/`approval_denied`/`policy_denied`/`budget_exceeded`/`gateway_error`/`unreachable`) stamp `attrs.handoff` with a W3C trace ID correlating to the gateway's hash-chained tape; dispatched attempts add a `keelway:<trace_id>` evidence link. ADR-032.
- M50: decision log — `decision` artifacts gain status lifecycle (`proposed`/`accepted`/`superseded`/`deprecated`) and supersession via `supersede_decision`; `GET /v1/artifacts/decisions` + `POST /v1/artifacts/decisions/supersede` + `pmcursor artifacts decisions`/`supersede`. ADR-031.

- **Product artifact store (M41)** — the PM-workspace entity layer: `Artifact` records (feedback sources, insights, opportunities, requirements, roadmap items, experiments, releases, decisions) persist per-org on file/SQLite/Postgres backends with typed evidence links (`artifact`/`contract`/`telemetry`/`external` refs + `verified_at`) so requirements trace to implementation and outcome evidence. `/v1/artifacts` CRUD + `/v1/artifacts/{id}/links` endpoints are org-credential-scoped (org keys and `pms_` sessions bound to their own org; deployment admin targets any org); `pmcursor artifacts create|list|show|update|link|unlink|delete` manages them locally. Selected via `PMCURSOR_ARTIFACT_BACKEND`/`PMCURSOR_ARTIFACT_STORE`, defaulting to the org backend. ADR-022.
- **Verified evidence links (M42)** — `POST /v1/artifacts/{id}/links` accepts `verify` + `repo_root`, and `pmcursor artifacts link --verify --repo-root <path>` resolves the ref before storing: `artifact` refs must exist in the same org, `contract` refs (`path[:line]`) must hit the repo index (line within file length), `telemetry` refs must name an indexed event, `external` refs can never be stamped. Verified links carry `verified_at`; failed verification stores nothing (422 / exit 2). `verify_evidence_link` in `artifacts.py` is the shared verifier. ADR-023.
- **Artifact graph UI (M43)** — the workspace gains an `Artifacts` view: org artifacts listed with kind-filter chips, verified-vs-inferred pills on every evidence link (`verified_at` stamps render green), inline create/link/unlink/delete flows, and a `Verify` checkbox that resolves `contract`/`telemetry` refs against the workspace repo root via the M42 verifier. The `[...path]` proxy now forwards `DELETE`. Store-unconfigured and unauthenticated deployments get explicit guidance states. ADR-024.
- **Feedback ingest (M44)** — `pmcursor ingest` for the Source end of the traceability chain: `pmcursor artifacts ingest --file <path>` and `POST /v1/artifacts/ingest` parse markdown/text (bullets + section headings), JSON (string/object lists), and CSV (title column + attr columns) feedback into verbatim `source` artifacts (`created_by: ingest`, `ingest_format`/`ingested_from` attrs). Shared `parse_feedback` in `src/pmcursor/ingest.py`; 422 on parse failure; org-key scoping enforced. ADR-025.
- **Priority scoring (M45)** — RICE (`reach`×`impact`×`confidence`/`effort`) computed on read from declared `attrs`: `GET /v1/artifacts/{id}/score`, `GET /v1/artifacts/scores` leaderboard, `pmcursor artifacts score|scores`. Missing factors return `score: null` + a `missing` list — never fabricated defaults; `verified_links`/`link_count` report evidence strength alongside, unfolded. `impact` accepts the named scale (minimal→massive). ADR-026.
- **AI PRD binding (M49)** — `src/pmcursor/prd.py` drafts PRD markdown from the org artifact graph: per-kind sections with attrs and evidence links marked `verified`/`inferred` — fabrication structurally impossible since content renders from stored artifacts. `GET /v1/prd/draft` + `pmcursor prd draft [--product] [--llm] [--out]`. Optional LLM writes only the executive summary from computed facts (`method` stamps deterministic vs claude; failure falls back). ADR-030.
- **Experiment binding (M48)** — `src/pmcursor/experiments.py` verifies an `experiment` artifact's declared `flag_key`/`metrics` attrs against the repo: flag call sites via `extract_feature_flags`, metrics against indexed telemetry events → `bound`/`partial`/`unbound`/`unknown` with real `file:line` citations. `GET /v1/artifacts/{id}/experiment?repo_root=` + `pmcursor artifacts experiment`. Flag-absence is `unbound` — an ungated experiment can't ship. ADR-029.
- **Release readiness (M47)** — `src/pmcursor/readiness.py` scores a scoping artifact's linked requirements on read: `artifact` links resolve to same-org `requirement` targets, each target's evidence links are re-validated via M46 freshness (`ready`/`at_risk`/`no_evidence` per requirement; `ready`/`at_risk`/`not_ready`/`no_scope` verdict), and RICE score + missing factors ride along. `GET /v1/artifacts/{id}/readiness?repo_root=` + `pmcursor artifacts readiness`. Conservative: `unknown` freshness counts toward `at_risk`. ADR-028.
- **Link freshness (M46)** — `verified_at` is a point-in-time stamp, so staleness is now *reported*, never silently cleared: `check_link_freshness` re-runs the M42 verifier against current state and returns `verified`/`stale`/`inferred`/`unverifiable`/`unknown` per link with a `detail` explaining failures. `GET /v1/artifacts/{id}/freshness?repo_root=` (org-workspace-root boundary enforced; contract/telemetry links without repo context report `unknown`) and `pmcursor artifacts freshness --artifact-id ... [--repo-root ...]` surface it; computed on read, stamps untouched. ADR-027.

- **Per-org usage metering + monthly quota** — `Org.usage_count`/`usage_period` count every metered request (org-key resolutions and `pms_` session traffic) per UTC month on all three `OrgStore` backends, with transparent `ALTER TABLE` migrations for existing SQLite/Postgres stores. `PUT /v1/orgs/{id}/quota` (deployment-admin only — quota is billing policy) and `pmcursor orgs set-quota --quota N` cap an org's monthly requests; the first request past the cap gets `429 Monthly request quota exceeded` and a `quota_exceeded` audit event. `0` = unlimited; deployment-admin traffic never meters. `OrgView` (`/v1/orgs*`) and `pmcursor orgs show` report usage + quota; `orgs migrate` carries the fields across backends. ADR-021.
- `pmcursor doctor` reports `audit_log_configured` — true when `PMCURSOR_AUDIT_LOG` is set to a non-empty value, matching the existing `sso_configured`/`org_store_configured` preflight pattern.
- The quota `429` response carries `Retry-After` — seconds until the next UTC-month metering rollover (RFC 6585).
- The hosted UI's API-access view reports per-org usage (`N req/M` + current period) from the `OrgView` usage fields.

### Fixed

- `whoami` now returns `expires_at: null` uniformly on org-key, deployment-admin, and open-mode branches (previously the key was absent outside SSO sessions).
- `pmcursor audit --limit` rejects values < 1 instead of silently returning an empty result.


## [0.4.0] - 2026-11-29

[0.4.0]: https://github.com/creova-gif/pmcursor/compare/v0.3.0...v0.4.0

### Added
- **Embedding-based evidence retrieval for semantic-audit** — `PMCURSOR_EMBED_KEY` (plus optional `PMCURSOR_EMBED_BASE`/`PMCURSOR_EMBED_MODEL`, OpenAI-compatible `/embeddings`: OpenAI, Azure, Ollama, vLLM) upgrades claim→file matching from IDF keyword scoring to a hybrid that adds `cos(claim, file)` to the rank score. Files sharing zero claim tokens (vocabulary mismatch — "session timeout" vs "idle expiry") now surface, with windows picked by argmax window-cosine. Embedding failures degrade to keyword scoring per claim; unset env = unchanged deterministic path. CLI, `/v1/semantic-audit`, and `pmcursor_semantic_audit` all take it via `default_embedder()`. ADR-020.
- **PostgreSQL org-registry backend** — `PMCURSOR_ORG_BACKEND=postgres` selects `PostgresOrgStore` (`src/pmcursor/pg_tenancy.py`), a shared-database backend for multi-replica/multi-service deployments: same `OrgStore` surface as file/sqlite (orgs, `pmk_` keys with roles, workspace roots, GitHub-org allowlists), per-org `SELECT ... FOR UPDATE` serialization on mutations, indexed key resolution, transparent reconnect. DSN via `PMCURSOR_PG_DSN` or `PMCURSOR_ORG_STORE`; `pmcursor orgs migrate --to postgres --to-store <dsn>` moves existing registries. Requires the `pmcursor[postgres]` extra (`psycopg>=3.2`). CI runs the backend against a real Postgres service. ADR-019.

### Added

- SQLite org-registry backend (ADR-011): `PMCURSOR_ORG_BACKEND=sqlite` gives a multi-writer-safe store (WAL + busy_timeout) so `WEB_CONCURRENCY>1` is supported with org keys — `run_server` only refuses multiple workers on the file backend now; key resolution is indexed; same `OrgStore` protocol, models, audit events, and `/readyz` probe. `pmcursor orgs --backend` selects it.
- `pmcursor doctor` reports `github_app_configured`, `org_store_configured`, and `org_store_healthy`.
- A gated `publish-pypi` job in `release.yml` publishes `dist/*` to PyPI via OIDC trusted publishing (no stored token) once `PYPI_PUBLISH_ENABLED=true` and a `pypi.org` trusted publisher are configured.
- `pmcursor orgs migrate --to file|sqlite --to-store PATH` copies the org registry between backends non-destructively — key hashes, revocation, `last_used_at`, and workspace roots carry over so existing `pmk_` keys keep resolving; the destination store must be empty (merging is refused).
- PyPI-ready packaging metadata in `pyproject.toml`: `readme`, SPDX `license = "MIT"`, `license-files`, author, classifiers, and project URLs; the release workflow now runs `twine check dist/*` so malformed metadata can't ship.
- Persisted audit log (ADR-014): `PMCURSOR_AUDIT_LOG=/path/audit.jsonl` funnels `pmcursor.audit` events through a store-backed log handler into an append-only JSONL store, and `GET /v1/audit-log` serves them back with org/event/since filters — org keys are scoped to their own events, reads self-audit as `audit_log_read`, and the UI gains an Audit log view. The store rotates to `<path>.1` at 32MB and reads are bounded across both generations.
- `pmcursor semantic-audit` (M31): extracts normative spec claims — obligations, prohibitions, numeric thresholds, and behaviors — then judges each against token-scored code-evidence windows with an LLM verdict (`implemented`/`partial`/`missing`/`unknown`) and a coverage score. Every model-cited `file:line` is verified against the repository; hallucinated citations are reported as rejected instead of trusted. `--offline` gives a deterministic claims+evidence report, and `--fail-on-missing` makes it a CI gate.
- The `pmcursor-drift` composite GitHub Action gained `semantic-audit` / `semantic-fail-on-missing` inputs (and a `semantic-exit-code` output): set `ANTHROPIC_API_KEY` on the step for verdicts, otherwise the report is deterministic claims+evidence.
- New MCP tool `pmcursor_semantic_audit` exposes the semantic audit to agent clients, returning `SemanticDriftReport` JSON with verified `file:line` evidence.
- New `POST /v1/semantic-audit` endpoint completes M31 surface parity (CLI + CI + MCP + HTTP): same auth, workspace-root, and per-org scoping as `/v1/drift/audit`; `offline: true` forces deterministic mode.
- `pmcursor eval` now also runs a deterministic semantic-audit benchmark: five seeded normative claims (one per claim kind) must all be extracted, and a scripted verdict citing one real + one fabricated `file:line` per claim must have every fabrication rejected — quantifying the citation-verification moat alongside the existing drift-recall gate.
- Semantic-audit evidence retrieval upgraded to IDF-weighted scoring (distinctive terms outrank corpus-common ones) and densest-window selection (a decoy early mention no longer wins over the implementation region).
- Org management API (ADR-015): `GET/POST /v1/orgs`, `GET /v1/orgs/me`, `POST /v1/orgs/{id}/keys`, `POST .../keys/{key_id}/revoke`, and `PUT /v1/orgs/{id}/roots` (atomic `OrgStore.set_workspace_roots` replace) move org lifecycle off the CLI so mutations land in the server's audit store; the UI gains an API Access view and the proxy gains `PUT`, caller-`Authorization` pass-through, and a `PMCURSOR_UI_PUBLIC` guard so an exposed UI never inherits the deployment token.
- Org-key roles (ADR-016): `OrgApiKey.role` (`admin`/`member`) splits org credentials — `orgs create` bootstraps each org's first key as `admin`, `_require_org_admin` lets org-admin keys issue/revoke keys for their own org only, `whoami` reports `role`, and SQLite stores migrate with a `BEGIN IMMEDIATE`-serialized `ALTER TABLE`.
- GitHub OAuth SSO (ADR-017): org members sign in with GitHub instead of receiving `pmk_` keys. `Org.github_orgs` allowlists GitHub-org slugs per PMCursor org (`PUT /v1/orgs/{id}/github-orgs`, `orgs set-github-orgs` — deployment-admin like roots); `/v1/auth/github/authorize` + `/callback` mint signed TTL-bound `pms_` session tokens delivered via URL fragment, with a browser-binding state cookie against login-CSRF and a `prec_` pre-session + `POST /v1/auth/github/select` for multi-org users; `whoami` reports `auth="sso"`; GHES supported.
- SSO member directory (ADR-018): each successful GitHub sign-in upserts `Org.sso_members` (`{subject, first_seen_at, last_seen_at, sign_in_count}`) on all registry backends; surfaced on `/v1/orgs` + `/v1/orgs/me`, a Members section in the API Access UI, and `sso-member(s)` in `orgs list`. Bookkeeping only — sessions stay stateless.
- Dedicated `SignInView` + unauthenticated gate: all credential UX (pmk_ connect, GitHub OAuth + `prec_` org picker, switch-org, sign-out) lives in one screen; a `whoami`-401 gate covers secured deployments (open mode never gates) and `ApiError` carries HTTP status.
- Dedicated `SecurityView` — session posture card (auth mode, org, role, subject, expiry), own-org SSO member directory, audit-log/API-access pointers; `whoami` now reports `expires_at` for `pms_` sessions so expiry shows instead of sessions silently dying.
- `pmcursor orgs show --org-id X` prints one org's full detail — keys (id/role/status/timestamps), workspace roots, GitHub-org allowlist, and SSO members; `--json` emits the `Org` model.
- `pmcursor audit` queries the persisted audit log offline — same store `PMCURSOR_AUDIT_LOG` configures (override with `--store`), with `--org-id`/`--event`/`--since`/`--limit` filters and `--json`.


### Fixed

- `fetch_user_org_slugs` now paginates `/user/orgs` (up to 10 pages) — users in >100 GitHub orgs no longer get a wrong SSO deny when their allowlisted org sits on a later page.

- Rewrote `docs/THREAT_MODEL.md` to match the shipped tenancy controls (removed an aspirational "GCP Secret Manager" claim that described a non-existent control) and added residual-risk limits (single-process state, file-backed registry, log-based audit trail).
- `GET /readyz` now probes the org store when `PMCURSOR_ORG_STORE` is configured and returns 503 while it is unreadable; `OrgRegistry` gained `verify()` and normalizes schema-invalid stores to `OrgRegistryError`.
- `run_server` now refuses `WEB_CONCURRENCY>1` when `PMCURSOR_ORG_STORE` is set (workers would clobber the file-backed registry) and warns that rate limiting, the index cache, and webhook dedup are per-process.
- `docs/DEPLOYMENT.md` now documents the single-worker requirement (`WEB_CONCURRENCY=1`) — the previous multi-worker example would have silently weakened the per-process rate limiter and org store — plus the org-key tenancy setup, `/metrics` admin auth for scrapers, and the GitHub App env surface.
- The dependency-free YAML fallback used for OpenAPI `.yaml` specs now parses block sequences flush-left under their parent key (valid YAML: `required:` followed by `- item` at the same indent) — `required` lists written that way were silently dropped, marking every field optional in extracted model contracts.
- `.env.example` now covers `PMCURSOR_BQ_EVENT_COLUMN` and `PMCURSOR_BQ_PROPERTIES_COLUMN`.
- Security audit events (`pmcursor.audit`) fired inside a request now carry `request_id=` matching the `X-Request-ID` response header and the JSON request log line, so auth failures, denials, and rate-limit events correlate end-to-end.
- The `pmcursor-drift` composite action now SHA-pins `actions/setup-python` like the workflows do, and a governance test requires a full commit SHA on every `uses:` across `.github/workflows/` and `.github/actions/` so floating tags can't be added back.
- The MCP stdio server now returns an `isError` tool result for any dispatch exception (previously, errors outside `PermissionError`/`FileNotFoundError`/`ValueError`/`TypeError` — e.g. an `OSError` mid-scan — propagated out of `handle_request` and killed the server loop).
- `parse_audit_line` now honors its documented first-field-wins rule — a `org_id=` token inside a caller-controlled field value (e.g. a repo path containing spaces) could overwrite tenant attribution on persisted audit events; the unauthenticated `repo_root_denied` event now emits `org_id=` first so the slot is claimed before the caller-controlled value.

## [0.3.0] - 2026-11-28

[0.3.0]: https://github.com/creova-gif/pmcursor/compare/v0.2.0...v0.3.0

### Added

- Hardened CI supply chain: every GitHub Action is pinned to a full commit SHA (Dependabot still bumps them), `ci.yml` declares least-privilege `contents: read` token permissions, and `docs/adr/README.md` indexes all ADRs.
- Added per-org workspace roots (ADR-010): org keys can only reach repositories under admin-registered `workspace_roots` (`pmcursor orgs add-root|remove-root`, audit-logged). **Tightening:** org keys with no registered roots now get 403 on repo-touching endpoints — previously any valid org key reached the full deployment workspace. Admin tokens, open mode, and webhook paths are unchanged.
- Added a security audit trail on the dedicated `pmcursor.audit` logger (ADR-009): structured `event=` lines for auth failures, admin denials, workspace containment rejections, rate-limit 429s, invalid webhook signatures, and org key lifecycle — with a test proving no credential material is logged.
- Hardened deployment surfaces (ADR-008): `GET /metrics` now requires admin auth (org keys get 403 — global counters span tenants); `.env.example` documents the full env surface; docker-compose passes tenancy/GitHub-App/telemetry vars and adds a `pmcursor-orgs` volume for the org store; Dependabot covers `npm` (`ui/`) and `docker`; CI gained a `docker` job that builds and smoke-checks the image.
- Added per-tenant isolation (ADR-007): org keys get `403` on deployment-level endpoints (`POST /v1/cache/clear`, `/v1/github-app/*`); rate limits bucket per-tenant (`org:<org_id>`) with an IP fallback; the repository index cache is namespaced per org so tenants never share cached `RepoMap`s.
- Added the team-tenancy foundation in `src/pmcursor/tenancy.py` (ADR-006): an `OrgRegistry` persisting organizations and `pmk_` API keys to a JSON store (`PMCURSOR_ORG_STORE`, CLI default `.pmcursor/orgs.json`). Keys are shown once and stored as SHA-256 hashes; `resolve_key` authenticates with constant-time comparison and stamps `last_used_at`. The API accepts org keys as bearer credentials alongside `PMCURSOR_API_TOKEN` and binds the resolved `org_id`; `GET /v1/whoami` reports which credential resolved. `pmcursor orgs create|list|issue-key|revoke-key` manages the registry.

## [0.2.0] - 2026-11-28

[0.2.0]: https://github.com/creova-gif/pmcursor/compare/v0.1.0...v0.2.0

### Added

- Deepened GitHub App PR automation (ADR-005): merge-queue support via `merge_group` `checks_requested` events, check-run reruns via `check_run` `rerequested` filtered by check-run name, and an upserted `<!-- pmcursor-drift -->` marker comment on the PR whenever a run fails — carrying the impact markdown and finding list (`PMCURSOR_GITHUB_APP_PR_COMMENTS=0` opts out). The app manifest now requests `merge_queues: read` and subscribes to `check_run`/`merge_group` events.
- Added GitHub App pull-request automation in `src/pmcursor/github_pr_automation.py`: when a `GitHubAppAuth` is configured, actionable `pull_request` webhook events (`opened`, `synchronize`, `reopened`, `ready_for_review`) queue a FastAPI background task that mints an installation token, streams the head-SHA tarball (50MB cap, safe `tarfile` extraction), indexes the tree, fetches the repo spec from candidate paths, computes PR impact, and posts a GitHub check run whose conclusion derives from the deterministic `DriftReport`. Pipeline failures post a `neutral` check run instead of failing silently. Disable with `PMCURSOR_GITHUB_APP_AUTO_RUN=0`; `PMCURSOR_GITHUB_API_BASE` targets GitHub Enterprise.
- Added a `ui` CI job (setup-node v7, `npm ci`, `tsc --noEmit`, `next build`).
- Added the interactive Next.js split-pane UI in `ui/` (Next.js 16 + React 19): `Workspace` client shell, `SpecPane` (editable Living PRD, severity-sorted findings table, edge-case checklist), `ContractsPane` (RepoMap browser for models/routes/telemetry/ADRs), `app/api/pmcursor/[...path]` server-side proxy (`PMCURSOR_API_URL`, `PMCURSOR_API_TOKEN` injected so no CORS is needed), and `lib/types.ts` TypeScript mirrors of the backend models.
- Added `POST /v1/index` returning a `RepoMap`, used by the UI's contracts pane.
- Added the installable GitHub App flow in `src/pmcursor/github_app.py` (`build_app_manifest`, `exchange_manifest_code` for the manifest-creation redirect `code`, `GitHubAppAuth` minting RS256-JWT installation tokens with a refresh-margin cache, `default_github_app` env wiring via `PMCURSOR_GITHUB_APP_ID` + `PMCURSOR_GITHUB_APP_PRIVATE_KEY`/`_PATH`) behind a new `pmcursor[github-app]` extra (`PyJWT[crypto]>=2.8`). New `pmcursor github-app manifest|convert|token` CLI subcommand; new `GET /v1/github-app/manifest`, `POST /v1/github-app/manifest/conversions`, and `POST /v1/github-app/installations/{installation_id}/token` endpoints (injectable via `create_app(github_app=...)`); the GitHub webhook now accepts `installation`, `installation_repositories`, and `installation_target` lifecycle events.
- Added live telemetry source connectors in `src/pmcursor/telemetry_connectors.py` (`TelemetryConnector` protocol, `LangfuseConnector` via the Langfuse public observations API with basic auth and pagination, `BigQueryConnector` behind a new `pmcursor[bigquery]` extra, `fetch_telemetry_events`, `ConnectorFetchError`, `TelemetryConnectorResult`). `telemetry-verify` now accepts `--source langfuse|bigquery` with `--limit` as an alternative to `--events-file`, and `POST /v1/telemetry/verify` accepts `source` + `limit` in place of `events`. Langfuse outbound URLs reuse the publisher's SSRF guard; BigQuery table/column identifiers are whitelist-validated before query construction.
- Added Claude-powered PM drift summaries in `src/pmcursor/llm.py` (`PMDriftSummary`, `summarize_drift_report`, `LLMClient` protocol, `AnthropicLLMClient`, `default_llm_client`) behind a new `pmcursor[llm]` extra (`anthropic>=2.0`), the `pmcursor summarize` CLI subcommand (with `--offline` and `--json`), and the `POST /v1/summarize` API endpoint. Ship recommendation, top risks, and suggested spec edits are always computed deterministically; Claude writes only the narrative and falls back to a template on any failure.
- Added `create_app(llm_client=...)` injection so API tests and embedders can supply a stub `LLMClient`.
- Added the FastAPI webhook server in `api/server.py` and the composite GitHub Action in `.github/actions/pmcursor-drift/action.yml`.
- Added Linear and Jira ticket auditing in `src/pmcursor/tickets.py` with the `pmcursor ticket-sync` CLI subcommand and `pmcursor serve` to launch the API server.
- Added the codebase-cited edge-case checklist generator in `src/pmcursor/checklists.py` with the `pmcursor checklist` CLI subcommand.
- Added `/v1/tickets/audit`, `/v1/checklist`, and `/v1/canvas` endpoints to the FastAPI server.
- Added `POST /v1/webhooks/linear`, `POST /v1/webhooks/jira`, `verify_linear_signature`, `verify_jira_signature`, and top-level `pmcursor` package exports (`audit_ticket_against_repo`, `generate_edge_case_checklist`).
- Added Prisma (`.prisma`) and GraphQL (`.graphql`/`.gql`) contract indexing in `src/pmcursor/indexer.py`.
- Added `step-summary` and `checklist` inputs to `.github/actions/pmcursor-drift/action.yml` to publish Markdown drift reports and edge-case checklists to GitHub Step Summary.
- Added optional `EdgeCaseChecklist` rendering in `render_split_pane_canvas` (`web/canvas.py`) with HTML escaping for all checklist fields.
- Added the release notes synthesizer and PRD scope coverage matrix in `src/pmcursor/release_notes.py` (`ScopeCoverageReport`, `pmcursor release-notes`, and `POST /v1/release-notes`).
- Added the MCP server and incremental repository cache in `src/pmcursor/mcp_server.py` (`PMCursorMCPServer`, `RepoIndexCache`, `pmcursor mcp`) alongside `.mcp.json` for IDE/agent integration.
- Added multi-repo contract federation in `src/pmcursor/federation.py` (`merge_repo_maps`, `index_federated_repos`) with the `pmcursor federate` CLI subcommand.
- Added feature flag & rollout contract verification in `src/pmcursor/feature_flags.py` (`extract_feature_flags`, `audit_feature_flags_and_rollout`, `FlagAuditReport`), the `pmcursor flags` CLI subcommand, and the `POST /v1/flags/audit` API endpoint.
- Added runtime telemetry sample verification in `src/pmcursor/telemetry_verify.py` (`verify_telemetry_samples`, `ObservedTelemetryEvent`, `TelemetryDriftItem`, `TelemetryVerificationReport`), the `pmcursor telemetry-verify` CLI subcommand, and the `POST /v1/telemetry/verify` API endpoint.
- Added bi-directional comment publishing in `src/pmcursor/publisher.py` (`publish_github_pr_comment`, `publish_linear_comment`, `publish_jira_comment`, `PublishResult`) and the org alignment dashboard via `pmcursor dashboard` and `GET /v1/dashboard`.
- Added the project milestone roadmap in `docs/ROADMAP.md` (`M1`–`M16` completed), `CONTRIBUTING.md`, and GitHub issue/PR templates under `.github/`.
- Added `GET /readyz` readiness probe (reporting cached repository count) and `X-Request-ID` / `X-Process-Time-Ms` observability middleware in `api/server.py`.
- Added production container packaging (`Dockerfile`, `.dockerignore`), [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md), and a Python `3.11`/`3.12` CI test matrix in `.github/workflows/ci.yml`.
- Added the `pmcursor doctor` diagnostic CLI subcommand in `src/pmcursor/cli.py` (with `--repo` and `--json`, reporting Python version, server extra availability, plugin manifest validity, and boolean secret configuration status without printing secret values).
- Added `POST /v1/cache/clear` in `api/server.py` to clear cached repository indexes.
- Added exponential-backoff retries on HTTP `429`, `5xx`, and `URLError` failures in `src/pmcursor/publisher.py`.
- Added the `pmcursor publish` CLI subcommand and `POST /v1/publish` endpoint in `api/server.py` to publish comments to GitHub PRs, Linear issues, and Jira issues.
- Added `PMCURSOR_CORS_ORIGINS` configuration for allowed CORS origins in `api/server.py`.
- Added `tests/test_release_consistency.py` to verify version parity across `pyproject.toml`, `.cursor-plugin/plugin.json`, and `.claude-plugin/plugin.json` and non-empty release files.
- Added `.env.example` and `docker-compose.yml` for local Docker Compose container startup and environment configuration.
- Added `.github/workflows/release.yml` for tag-driven release automation and `SECURITY.md` for vulnerability reporting policy.
- Added SARIF 2.1.0 export in `src/pmcursor/sarif.py` (`drift_report_to_sarif`) and the `--sarif` flag on `pmcursor drift` for GitHub Code Scanning integration.
- Added `.github/CODEOWNERS`, `.github/dependabot.yml`, and `.github/workflows/security.yml` for repository ownership, automated dependency updates, and CI security scanning.
- Added [docs/API_REFERENCE.md](docs/API_REFERENCE.md) documenting FastAPI authentication, error codes, security headers, HTTP endpoints, and MCP stdio tools.
- Added `run_performance_benchmark` in `evals/benchmark.py` for throughput and latency benchmarking.
- Added `pmcursor_rate_limited_total` and `pmcursor_webhook_duplicates_total` Prometheus counters on `GET /metrics` in `api/server.py`.
- Added `pytest-cov` with a `>= 80%` coverage gate (`--cov-fail-under=80`) in `.github/workflows/ci.yml`.
- Added responsive mobile layout (`@media (max-width: 900px)`) and clear-filter UX in `web/canvas.py`.

### Changed

- Extracted `build_parser` into `src/pmcursor/_cli_parser.py` for maintainability.
- Modularized multi-stack contract indexing into `src/pmcursor/_multistack_indexer.py`.

### Accessibility

- Added WCAG 2.1 AA accessibility enhancements in `web/canvas.py`, including semantic landmarks, skip-to-workspace navigation, `:focus-visible` focus rings, and live filter announcements.

### Performance

- Integrated `RepoIndexCache` in `api/server.py` to cache repository contract indexes across API requests.

### Security

- Added `_validate_outbound_url` SSRF guard in `src/pmcursor/publisher.py` enforcing `https://` and blocking embedded credentials, localhost, link-local, and RFC1918 private IPs by default (`allow_private_urls=False`).
- Added `_SlidingWindowRateLimiter` (`PMCURSOR_RATE_LIMIT_PER_MIN`) in `api/server.py` returning HTTP `429` with `Retry-After` when exceeded (`/health` and `/readyz` probes exempt), with bounded `max_clients=10_000` LRU eviction and opt-in `PMCURSOR_TRUST_PROXY` support for `X-Forwarded-For` client IP resolution behind reverse proxies.
- Added `_DeliveryDeduplicator` in `api/server.py` to deduplicate replayed webhooks via `X-GitHub-Delivery`, `Linear-Delivery`, and `X-Atlassian-Webhook-Identifier` (Jira) headers.
- Added security response headers (`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`) in `api/server.py`.
- Added `threading.RLock` locking to `RepoIndexCache` in `src/pmcursor/mcp_server.py` for thread-safe concurrent access.
- Added `metrics_lock` synchronization for thread-safe request metrics updates in `api/server.py`.
- Added a `2MB` webhook payload cap returning HTTP `413` on oversized webhook requests in `api/server.py`.
- Added a server bind guard requiring `PMCURSOR_API_TOKEN` when binding to non-loopback hosts, `WEB_CONCURRENCY` worker configuration, graceful CLI handling when `pmcursor[server]` extras are not installed, and Markdown table cell escaping.

### Fixed

- Made `tests/test_repo_governance.py` action-version assertions version-agnostic so Dependabot action bumps no longer break the suite.

## v0.1.0 (2026-11-25)

### Added

- Implemented `EXP-1` contract extractors for Zod schemas, Next.js App Router routes, OpenAPI specifications, and SQL DDL tables in `src/pmcursor/indexer.py`, alongside Pydantic models, FastAPI routes, and architecture decision records.
- Implemented `EXP-2` automated PRD repair via `fix_prd_markdown` in `src/pmcursor/drift.py` and the `pmcursor fix-prd` CLI subcommand.
- Implemented `EXP-3` pull request impact analysis via `verify_github_signature` and `compute_pr_impact` in `api/__init__.py` and the `pmcursor pr-impact` CLI subcommand.
- Implemented `EXP-4` telemetry contract indexing for `track_event`, PostHog, Vercel Analytics, Langfuse, and BigQuery, plus PRD `telemetry:` drift checks.
- Implemented `EXP-5` interactive split-pane HTML spec canvas generation via `render_split_pane_canvas` in `web/canvas.py` and the `pmcursor canvas` CLI subcommand.
- Added CLI subcommands in `src/pmcursor/cli.py`: `index`, `drift`, `fix-prd`, `pr-impact`, `canvas`, `validate-plugin`, and `eval`.
- Packaged PMCursor as a Cursor and Claude plugin with `.cursor-plugin/plugin.json`, `.claude-plugin/plugin.json`, `rules/`, `skills/`, and `agents/`.

### Security

- Implemented `SEC-1` path containment within `repo_root`, `2MB` file size caps, and `(OSError, UnicodeDecodeError)` error handling in `src/pmcursor/indexer.py` and `src/pmcursor/drift.py`.

### Verification

- The test suite passed 10 of 10 tests via `PYTHONPATH=src:. pytest`.
- The evaluation benchmark reported 100.0% schema and route mismatch recall, 5 of 5, and 0 unflagged fabricated file citations, 2 of 2 caught, via `PYTHONPATH=src python3 -m pmcursor.cli eval --json`.
