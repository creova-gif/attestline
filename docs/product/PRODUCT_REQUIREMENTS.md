# Attestline Product Platform — PRD (CREOVA Directive)

**Status:** proposed · **Author:** Devin (autonomous campaign) · **Date:** 2026-12-01

## 0. Strategy reconciliation — read first

The directive asks for "a complete PM platform." The existing positioning (`ATTESTLINE_PRODUCT_STRATEGY.md`) deliberately says *not* a PM tool — "Product Engineering Intelligence." These reconcile as:

> **Attestline = the evidence-native PM workspace.** Every PM artifact — feedback, opportunity, requirement, roadmap item, release, decision — is evidence-linked by construction, and every downstream artifact is code-verified. The verification loop (the moat) becomes the backbone *through* the PM lifecycle, not a side tool.

We do **not** build commodity PM surface (rich text editor, comments/mentions, real-time collab, issue tracker) — JPD/Linear/Notion own that and it's not the moat. We build the evidence chain *around* requirements and *through* delivery.

## 1. North star & metrics

**North star:** "From customer signal to shipped line — every link inspectable."

| Metric | Target | Verified by |
|---|---|---|
| Evidence coverage | ≥80% of requirements linked to ≥1 evidence source | `GET /v1/artifacts?kind=requirement` reports link counts |
| Fabricated citations | 0 (existing moat, preserved) | `attestline eval` (existing gate) |
| Feedback→release trace time | <30s to walk a requirement's full chain | E2E journey test |
| Time-to-first-artifact | <5min onboarding → first linked requirement | Onboarding funnel (when shipped) |

## 2. Entity model (the core architectural gap)

Today: orgs persist; product artifacts are computed per-request and vanish. The platform needs a **product artifact layer** — durable, org-owned entities on the existing `OrgStore`/Postgres floor.

```
Org (exists) └── Product/Workspace
  ├── Source        — feedback item (quote/vote/ticket; kind, weight, author, captured_at)
  ├── Insight       — distilled observation; links → Source(s)
  ├── Opportunity   — problem worth solving; links → Insight(s)
  ├── Requirement   — REQ-NNN; links → Opportunity + verified contract citations (file:line, model.field, route)
  ├── RoadmapItem   — Requirement(s) + horizon (now/next/later or release)
  ├── Experiment    — hypothesis + metric + telemetry events; verified by telemetry-verify engine
  ├── Release       — version + shipped Requirements + computed readiness/notes (engines exist)
  └── Decision      — immutable record (what/why/by-whom + artifact links); complements audit log
```

Every entity carries `evidence_links: [{kind: source|contract|telemetry|decision, ref, verified_at}]` — the differentiator made structural.

## 3. Module scope (directive → milestone shape)

| Module | Build | Reuse |
|---|---|---|
| Workspaces | `Product` entity + per-org listing | OrgStore backend ladder |
| Feedback repo | `Source` CRUD + ingest API + kinds/weights | tenancy, metering, audit |
| Discovery/insights | `Insight` + link graph | embeddings (theme clustering, opt-in) |
| Opportunities | `Opportunity` + insight links | — |
| Requirements | `Requirement` + **verified contract links** (not free text) | indexer, drift verifier |
| AI PRDs | `PRD doc` = generated markdown bound to Requirement set; semantic-audit keeps it honest | llm.py, semantic_drift |
| Prioritization | scoring on Opportunity: `Σ(insight weight) + effort/impact fields` | — |
| Roadmaps | `RoadmapItem` + horizon view | Release engines |
| Releases | `Release` entity binding Requirements + existing readiness/notes | release_notes.py, readiness |
| Experiments | `Experiment` + telemetry verification | telemetry-verify |
| Decisions | `Decision` append-only log | audit log channel |
| Handoffs | **Keelway bridge**: approved Requirement → engineering task w/ P-10 approval + tape receipt ref | keelway-mcp-gateway |
| Multiplayer AI | sessions already stateless; shared-artifact comments+approval workflow | sso_members, audit |

## 4. Remediation backlog — prioritized

| # | Item | Why first | Effort |
|---|---|---|---|
| P0 | **Artifact store layer** (`ArtifactStore` protocol + file/sqlite/pg impls, on `OrgStore` floor) | Unblocks everything; mirrors proven pattern | L |
| P0 | **`/v1/artifacts` CRUD + org-scoped auth + metering** | API surface for all modules | M |
| P0 | **`attestline artifacts` CLI** (create/link/list/show) | Dogfood + agent surface | M |
| P1 | **Requirement–contract verified links** (`link` validates `file:line`/contract exists) | The moat touching the new layer | M |
| P1 | **UI: Artifacts view** (list/detail, evidence pills) | Visibility; design `19Q-0`/`OZ-0` patterns | M |
| P1 | **Feedback ingest** (`POST /v1/artifacts` source kind + `attestline ingest <file>`) | Funnel start | S |
| P2 | **Prioritization scoring + matrix view** | JPD parity on our terms | M |
| P2 | **AI PRD generation bound to requirements** (semantic-audit verified) | Flagship Living-PRD depth | L |
| P2 | **Decision log** + `attestline decide` | Cheap, differentiating | S |
| P3 | **Roadmap view + Release entity binding** | Completes loop | M |
| P3 | **Experiment entity + telemetry-verify binding** | Analytics loop | M |
| P3 | **Keelway bridge** (`attestline handoff <req>` → gated task + receipt link) | CREOVA integration | M |
| P4 | **Onboarding funnel, demo workspace, billing (Stripe)** | Business decisions needed | L |
| P4 | **Marketing site** (11 artboards designed) | Launch collateral | M |
| P5 | Multiplayer presence/comments, custom fields, integrations beyond GitHub | Post-PMF | L |

## 5. Explicit non-goals (this wave)

- Real-time collaborative editing, comments/mentions (commodity; P5 revisit)
- Competing with Jira/Linear on issue tracking — we hand off, not host
- Billing/pricing mechanics beyond M40's metering (business decision)
- SAML/SCIM enterprise SSO (GitHub SSO + pmk_ covers current ICP)
- Renaming (documented risk; not blocking the platform build)

## 6. Release-gate posture

Current: **public beta** for the verification engine (v0.4.0, OSS). The artifact layer moves toward **commercial beta** when: artifacts persist per-org, quota applies, audit trails writes, UI exposes the chain, and one E2E journey (feedback→requirement→verified contract→handoff→release) passes.
