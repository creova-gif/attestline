# Architecture Decision Records

Non-trivial design choices for Attestline are recorded here per `AGENTS.md`. Use
`000-template.md` for new entries and number them sequentially.

| ADR | Decision |
|-----|----------|
| [001](001-contract-first-repo-indexing.md) | Contract-first repository indexing |
| [002](002-cursor-plugin-and-gstack-skill-architecture.md) | Cursor plugin and GStack skill architecture |
| [003](003-fastapi-webhook-server-and-github-action.md) | FastAPI webhook server and composite GitHub Action |
| [004](004-github-app-pull-request-automation.md) | GitHub App pull-request automation pipeline |
| [005](005-pr-automation-merge-queue-rerun-and-comments.md) | PR automation — merge queue, check-run reruns, and failure comments |
| [006](006-team-tenancy-org-registry-and-org-api-keys.md) | Team tenancy — org registry and per-org API keys |
| [007](007-per-tenant-isolation-admin-gating-scoped-rate-limits-and-caches.md) | Per-tenant isolation — admin gating, scoped rate limits, scoped caches |
| [008](008-metrics-auth-and-deployment-hygiene.md) | Metrics endpoint auth and deployment hygiene |
| [009](009-security-audit-event-logging.md) | Security audit event logging |
| [010](010-per-org-workspace-roots.md) | Per-org workspace roots — least-privilege repo access for org keys |
| [011](011-sqlite-org-registry-backend.md) | SQLite org-registry backend for multi-writer deployments |
| [012](012-org-registry-backend-migration.md) | Org-registry backend migration preserving key hashes |
| [013](013-ui-design-token-adoption.md) | UI design-token adoption (Attestline brand) |
| [014](014-persisted-audit-log.md) | Persisted audit log store and org-scoped /v1/audit-log |
| [015](015-org-admin-api.md) | Admin-gated org management API (/v1/orgs*) |
| [016](016-org-key-roles.md) | Roles on org API keys (admin / member) |
| [017](017-github-oauth-sso.md) | GitHub OAuth SSO minting org-scoped session tokens |
| [018](018-sso-member-directory.md) | SSO member directory — sign-ins upsert an org member record |
| [019](019-postgres-org-registry-backend.md) | PostgreSQL org-registry backend for multi-replica deployments |
| [020](020-embedding-evidence-retrieval.md) | Embedding-based evidence retrieval for semantic audit |
| [021](021-per-org-usage-metering-and-monthly-quota.md) | Per-org usage metering and monthly request quota |
| [022](022-product-artifact-store.md) | Product artifact store — durable org-owned PM entities with typed evidence links |
| [023](023-verified-evidence-links.md) | Verified evidence links — refs resolve against index/store before `verified_at` stamps |
| [024](024-artifact-graph-ui.md) | Artifact graph UI — workspace view with verified-vs-inferred evidence pills |
| [025](025-feedback-ingest.md) | Feedback ingest — markdown/JSON/CSV parsed into verbatim source artifacts |
| [026](026-priority-scoring.md) | Priority scoring — declared RICE on read, honest missing factors |
| [027](027-link-freshness.md) | Link freshness — staleness reported per-link, stamps never auto-mutated |
| [028](028-release-readiness.md) | Release readiness — per-requirement evidence verdicts composed from freshness + scoring |
| [029](029-experiment-binding.md) | Experiment binding — declared flags/metrics verified against repo call sites and telemetry index |
| [030](030-ai-prd-binding.md) | AI PRD binding — PRD drafts rendered from the artifact graph; LLM narrates, never invents |
| [031](031-decision-log.md) | Decision log — status lifecycle + supersession chains on `decision` artifacts; history preserved, `current` always trustworthy |
| [032](032-keelway-handoff.md) | Keelway handoff — requirement artifacts become gated MCP tasks; Cedar/P-10 enforced gateway-side, trace-ID-correlated tape receipts |
| [033](033-e2e-journey.md) | E2E journey — the full feedback→release chain as a deterministic CI test; the commercial-beta release gate |
| [034](034-roadmap-view.md) | Roadmap view — horizon-grouped `roadmap_item` projection binding releases + resolved requirements, scored on read |
| [035](035-onboarding-checklist.md) | Onboarding checklist — nine funnel steps computed from stored artifacts; done steps cite the satisfying artifact id |
| [036](036-demo-workspace-seed.md) | Demo workspace seed — nine-artifact evidence chain with genuinely verified links; idempotent, handoff honestly left open |
| [037](037-marketing-site.md) | Marketing site — static `site/` implementing the 9-artboard spec; honest claims, planned-pricing badge, zero trackers |
| [038](038-billing-groundwork.md) | Billing groundwork — in-code plan catalog (community active, paid tiers honestly "planned"), `Org.plan` on all store backends, Stripe checkout/webhook scaffold that fails closed until configured |
| [039](039-custom-fields.md) | Custom fields — typed `(org, product, key)` definitions over artifact `attrs`; create-time required enforcement, product-scoped overrides, org-admin-gated writes |
| [040](040-citation-repair-flow.md) | Citation repair — `/v1/fix-prd` dry-run/apply endpoint + Verify-section UI; traversal-guarded writes, audit-logged, verified tick only after re-audit |
| [041](041-federation-endpoint.md) | Federation — `/v1/federate` endpoint + workspace screen; alias-validated, per-root tenancy boundary, alias-prefixed merged RepoMap + optional drift report |
| [042](042-repo-disconnect.md) | Repo disconnect — `POST /v1/orgs/{id}/roots/remove` (org-admin, narrowing-only) + cache purge under the removed root + Connected repositories card in API access |
| [043](043-production-billing-flow.md) | Production billing — Team $29/mo self-serve via Stripe Checkout/portal, subscription webhooks authoritative for plan/status, period-end cancel/resume, plan-quota entitlements when configured, Billing UI view |
