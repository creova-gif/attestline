# Attestline — Design Workstream Discovery & Capability Registry

**Status:** Research complete (Phase 1)
**Branch:** `design/brand-identity-and-product-system`
**Date:** 2026-XX (recorded at discovery)

---

## 1. What was inspected

| Artifact | Path | Notes |
|---|---|---|
| Product README | `README.md` | CLI usage, architecture, adapted patterns |
| Project spec | `PROJECT_SPEC.md` | Business model, ICP, eval thresholds |
| UI README | `ui/README.md` | Next.js + FastAPI proxy model |
| UI source | `ui/app`, `ui/components` | 3 components, 1 page, 1 proxy route |
| Styling | `ui/app/globals.css` | Ad-hoc CSS, no token system |
| Static canvas | `web/canvas.py` | 824-line HTML generator (verified working) |
| ADRs | `docs/adr/001`–`010` | Contract-first indexing → per-org workspace roots |
| Docs | `docs/API_REFERENCE.md`, `ROADMAP.md`, `DEPLOYMENT.md`, `THREAT_MODEL.md` | Reviewed for capability claims |
| Branches | `git branch -a` | 40+ remote branches; active engineering workstream |
| Canvas run | `attestline canvas --prd PROJECT_SPEC.md --repo .` | **Verified: renders, score 76/100** |

**Not yet done (explicitly open):**
- Full Next.js UI run against live `attestline serve` (needs `attestline[server]` env).
- Live Linear/Jira sync verification (requires credentials).
- MCP server and plugin-install verification.
- The 15 Wappalyzer CSV reports were referenced in the brief but are not in this repo — design research proceeds without them unless supplied.
- Trademark/naming clearance research (public-record check only; no legal opinion).

## 2. Capability registry

Legend: **I** implemented & verified · **IU** implemented, unverified by design workstream · **P** partial · **PL** planned/documented only · **M** missing.

### Verification engine (CLI + library)

| Capability | Status | Evidence |
|---|---|---|
| Contract indexing (Pydantic, Zod, Prisma, GraphQL, FastAPI, Next.js, OpenAPI, SQL DDL, ADRs) | I | `indexer/`, `attestline index` documented + tested in CI |
| Telemetry indexing (PostHog, Vercel Analytics, Langfuse, BigQuery) | I | README; drift audit covers telemetry |
| Drift audit (schema/route/telemetry) | I | `attestline drift`, verified via canvas run |
| Fabricated `file:line` citation detection | I | README; eval asserts 0 fabricated paths |
| `fix-prd` citation repair | I | README command 3 |
| PR impact analysis | I | `attestline pr-impact` |
| Edge-case checklist generation | I | `attestline checklist`; UI button exists |
| Ticket sync (Linear/Jira audit) | IU | `attestline ticket-sync`; live sync unverified |
| Release notes generation | IU | merged via `feat/release-notes-scope-coverage-and-roadmap` |
| Scope coverage | IU | same branch |
| Feature flag audit | IU | `feat/feature-flags-and-repo-federation` |
| Multi-repo / repo federation | IU | same branch |
| Eval benchmark | I | `attestline eval` |
| Plugin validation (Cursor + Claude manifests) | I | `validate-plugin`; manifests exist at repo root |
| SARIF export for GitHub Code Scanning | I | `feat/canvas-a11y-and-sarif-export` |

### Service & integrations

| Capability | Status | Evidence |
|---|---|---|
| FastAPI service (`attestline serve`, `/v1/*`) | IU | `api/`; ADR-003; UI proxy expects it |
| Webhook server + GitHub Action | IU | ADR-003/004 |
| PR automation + merge queue | IU | ADR-005; `feat/m21-pr-automation` |
| Org registry + API keys (team tenancy) | IU | ADR-006; `feat/m23-team-tenancy` |
| Per-tenant isolation, scoped rate limits | IU | ADR-007 |
| Metrics auth, security audit event log | IU | ADR-008/009 |
| Per-org workspace roots | IU | ADR-010; HEAD on main |
| MCP tools | IU | `feat/mcp-server-and-m12-milestone` |

### User interface

| Capability | Status | Evidence |
|---|---|---|
| Split-pane spec canvas (PRD left, contracts right) | P | `ui/components/Workspace.tsx` — exists but single-screen, no navigation |
| Editable PRD pane | P | `SpecPane.tsx` — textarea-level editing only |
| Alignment score strip, drift findings, status chips | P | rendered post-audit |
| Edge-case checklist pane | P | on-demand button |
| App shell / navigation / routing | M | single `page.tsx`, no router use |
| Auth / org selection in UI | M | token is server-injected; no user identity in UI |
| Onboarding | M | none |
| Dashboards (release readiness, coverage, flags) | M | data exists in CLI, no UI surface |
| Command palette, global search, notifications | M | none |
| Evidence inspector as a first-class surface | M | contracts pane is read-only list |
| Branch/commit selection, revision history | M | none |
| Stale-evidence / AI-vs-verified distinction in UI | M | critical design requirement, not implemented |

### Commercial surface

| Capability | Status | Evidence |
|---|---|---|
| Hosted workspace | PL | pricing spec implies Team SaaS |
| Billing/subscription | M | none |
| Marketing site | M | none |
| Brand identity / logo / tokens | M | this workstream |

## 3. Grounded product facts (for messaging discipline)

- **What it is:** deterministic, contract-first verification that PRDs match repository reality. Indexing is AST/Tree-sitter based, not raw-repo-in-context (ADR-001).
- **Anti-hallucination is the product:** eval targets are *0 fabricated file paths* and *≥85% recall* on intentional spec-vs-code mismatches. This is the differentiator — verification with citations, not vibes.
- **Business model (spec):** open-source CLI/GitHub App + Team SaaS at $29–49/PM/mo. ICP: technical PMs, heads of product, founders at 10–200 person companies on GitHub + Linear/Jira.
- **Distribution surface:** CLI, GitHub Action/App, MCP tools, Cursor plugin, Claude plugin, FastAPI, Next.js UI. Developer-first; UI is currently a thin client.
- **UI truth today:** one screen, no navigation, no auth, no org concept, no dashboards. The brief's 48-screen inventory is almost entirely *design exploration*, not implementation. Every design doc must label itself accordingly.

## 4. Workstream separation

- Design branch: `design/brand-identity-and-product-system`, cut from `main` at `96cdf75`.
- Engineering is actively landing milestone PRs (M21–M27) touching `api/`, `src/attestline/`, `indexer/`, `.github/`, and `ui/`.
- **Design workstream owns:** `docs/design/**`, `brand/**` (new), and any future `ui/` proposals behind review.
- **Design workstream does not touch:** `api/`, `src/`, `indexer/`, `tests/`, `.github/`, `web/canvas.py` (engineering-owned, but a design reference), `ui/` source without a reviewed proposal PR.
- Conflict surface today is low: no open engineering branch modifies `docs/design/**` or `brand/**` because neither existed.
- Changes needing engineering approval (recorded for handoff): design-token adoption in `ui/app/globals.css`, any new UI routes, dependency additions to `ui/package.json`, API response fields required by dashboard designs.

## 5. Naming risk — verified facts only

- "Attestline" collides with **Cursor** (Anysphere) in the same buyer's head and the same ecosystem — the repo literally adapts `cursor/plugins` conventions and ships a Cursor plugin.
- `attestline` PyPI/npm/domain availability and USPTO/EUIPO marks **not yet checked** — see `ATTESTLINE_NAMING_RESEARCH.md` for the planned work; do not claim clearance.
- Repo name preserved per brief. Any rename is a separate, explicitly approved decision.

## 6. Open questions for the user

1. **Paper availability** — is there a Paper workspace/file to write to, or should deliverables stay as structured specs + SVG/HTML assets in-repo until access exists?
2. **The 15 Wappalyzer CSVs** — attach them to the repo or accept public web research as substitute?
3. **Direction approval** — brief asks for A + B developed. Deliver as written specs first (this branch), or also as visual HTML mood-board artifacts?
4. **UI verification** — authorize installing `attestline[server]` deps to run `serve` + Next.js for real screenshots?
