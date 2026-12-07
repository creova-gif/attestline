# Attestline — Current-State Audit (CREOVA Directive, Phase 0)

**Date:** 2026-12-01 · **Base:** `d30050e` (main, v0.4.0 + 6 commits) · **Method:** code-verified inventory, not doc claims. Every row cites shipped code or names the absence.

## 1. What exists today — verified

| Layer | Evidence | Maturity |
|---|---|---|
| Contract indexer | `src/attestline/indexer.py` — AST/regex extractors for Pydantic, Zod, Next.js routes, OpenAPI, SQL DDL, ADRs, telemetry events; 2MB cap, path-safe | Production |
| Drift verification | `src/attestline/drift.py` — citation `file:line` verification, `fix-prd` self-healing, 0-fabricated-citation eval | Production |
| Semantic audit | `semantic_drift.py` + `embeddings.py` — normative-claim extraction, LLM judge, IDF+cosine hybrid evidence retrieval, offline mode | Production |
| Delivery gates | GitHub App PR automation (`github_pr_automation.py`), check runs, merge queue, `pr-impact`, flags/telemetry/summary audits | Production |
| Release intelligence | `release_notes.py`, readiness scoring, scope coverage, `PublishView`/`ReadinessView`/`ReleaseNotesView` | Engine prod, UI partial |
| Multi-tenancy | `tenancy.py`/`sqlite`/`pg_tenancy.py` — file→sqlite→postgres `OrgStore`, `pmk_` keys + roles, `pms_` SSO, roots, usage metering + quota (M40) | Production |
| Security | audit log (`ATTESTLINE_AUDIT_LOG`), request-id correlation, HMAC webhooks, SSO member directory | Production |
| UI | Next.js 16 app — 13 views (Workspace/Verify/Release/Admin/Account IA), token-adopted dark theme | ~13 of 53 designed screens |
| Distribution | CLI (`pip`), MCP server, GitHub Action, dual plugin manifests, v0.4.0 wheel | Production |

## 2. Directive modules × current state

| Directive module | Shipped today | Gap |
|---|---|---|
| Product portfolio & workspaces | Org tenancy (orgs, keys, SSO, roots, quota) | No Product/Workspace entity under orgs |
| Product discovery | — | New surface |
| Feedback & research repository | — | New surface (largest net-new domain) |
| Opportunity mapping | — | New surface |
| Strategy & objectives | — | New surface (OKR layer) |
| AI-generated + editable PRDs | Living-PRD spec pane; LLM client; semantic audit | No PRD entity/store/versioning |
| Requirements traceability | `file:line` citation verification | No REQ entity graph; citations are doc-side |
| Roadmaps | Release entities CLI-side | No roadmap view/entity |
| Prioritization frameworks | — | New surface (scoring) |
| Stories & acceptance criteria | Edge-case checklist generation | Partial — generation exists, no entity |
| Release management | release-notes, readiness, gates, scope coverage | Engine prod; no Release entity/UI depth |
| Experiment management | `telemetry-verify` checks PRD telemetry claims | Experiment entity missing |
| Product analytics | telemetry contracts | Partial — verify exists, dashboards don't |
| Decision history | audit log, ADR indexing | Partial — decisions aren't first-class entities |
| Stakeholder reporting | HTML canvas, release notes | Partial |
| Engineering/design handoffs | GitHub App PR gates, tickets view | Exists; Keelway bridge new |
| Keelway integration | sibling repo (`keelway-mcp-gateway`, Rust MCP gateway: Cedar policy, P-10 approval gates, hash-chained tape) | No bridge code |

## 3. Honest weaknesses

1. **All PM-side data is file/ephemeral.** Orgs persist; product artifacts (specs, findings, releases) are computed per-request — nothing a PM produces is a durable, org-owned entity. This is the platform's core architectural gap.
2. **~13/53 designed screens shipped.** Biggest designed-but-absent: Living PRD depth (REQ pills, evidence inspector), onboarding funnel, evidence inspector, marketing site.
3. **No multiplayer/collab** (comments, presence, shared sessions) — entirely greenfield.
4. **No billing/subscription** — metering+quota enforcement shipped (M40), plans/Stripe are a business decision.
5. **Naming risk unresolved** — `attestline.com` (FathomKey PII) + Cursor adjacency documented in `ATTESTLINE_NAMING_RESEARCH.md`; never resolved.
6. **Marketing site: 11 designed artboards, 0 shipped.**

## 4. What NOT to rebuild

Org tenancy, auth (pmk_/pms_/SSO), metering+quota, audit log, indexer, drift engine, GitHub App automation, release-notes/readiness engines — all production-verified. The directive's modules build *on* this floor, not beside it.
