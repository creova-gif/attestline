# Attestline — Information Architecture

**Status:** Design proposal — not implemented. Current UI = 1 screen, no navigation (`ui/app/page.tsx` only). This IA is the proposal for the multi-screen workspace.
**Naming:** capability names from `ATTESTLINE_BRAND_STRATEGY.md` §7 — Verify / Canvas / Index / Ship / Connect.

---

## 1. Navigation model

Six top-level areas in a left nav rail (shell anatomy: p-C-0 `D0-0` desktop, `ZN-0` tablet, `KV-0` mobile).

| # | Area | Contains | Screens (see `ATTESTLINE_SCREEN_INVENTORY.md`) | Engine status |
|---|---|---|---|---|
| 0 | **Workspace** | Home/dashboard, projects, notifications, search, command palette | Workspace + project dashboards, notifications | dashboards M (data: `GET /v1/dashboard` IU) |
| 1 | **Verify** | Living PRD (Canvas), requirements, drift findings, evidence inspector, edge cases, citation repair, verification history | `L-0`, `R3-0`, `GC-0`, `OZ-0`, `V8-0`, repair flow, history | core engine I |
| 2 | **Index** | Repositories, contracts explorer, contract comparison, ADR explorer, index runs, multi-repo federation | repo list/detail, contract explorer, compare, ADRs, federation | engine I (`federate` IU) |
| 3 | **Ship** | Release readiness, gate checklist, scope coverage, release notes, report export, flags, telemetry | `IY-0`, `R4-0`, `12O-0`, gate detail, coverage, flags, telemetry, export | engine I/IU |
| 4 | **Connect** | GitHub App, Linear, Jira, MCP, webhooks, telemetry sources | integrations overview + 5 detail screens | engine IU |
| 5 | **Admin** | Org settings, members, API keys, security & privacy, audit log, billing, preferences | org/admin, members, keys, security, audit, billing, prefs | engine IU; billing in flight |

Rail order follows the product loop: **Index → Verify → Ship** — Connect feeds Index; Admin is settings, not workflow.

## 2. Hierarchy & routes (proposed)

```
/                              → Workspace home (dashboard)
/verify                        → Living PRD workspace (= today's only screen, upgraded)
/verify/requirements           → Requirements table (R3-0)
/verify/drift                  → Drift findings (GC-0)
/verify/drift/:id              → Finding detail / remediation
/verify/evidence/:id           → Evidence inspector (OZ-0)
/verify/checklist              → Edge cases (V8-0)
/verify/repair                 → Citation repair flow
/verify/history                → Verification history
/index                         → Repositories
/index/repos/:id               → Repo detail + index runs
/index/contracts               → Contract explorer
/index/compare                 → Contract comparison
/index/adrs                    → ADR explorer
/index/federation              → Multi-repo alignment
/ship                          → Release readiness (IY-0)
/ship/gates                    → Gate checklist detail
/ship/coverage                 → Scope coverage matrix
/ship/notes                    → Release notes (R4-0)
/ship/pr-check                 → PR check — drift gate (12O-0)
/ship/flags                    → Feature flag verification
/ship/telemetry                → Telemetry verification
/ship/export                   → Report export
/connect                       → Integrations overview
/connect/github|linear|jira|mcp|webhooks
/admin                         → Org settings, members, keys, security, audit, billing, prefs
/onboarding                    → Connect repo → index → first audit (KT-0/R2-0)
```

## 3. Progressive disclosure

| Depth | Surfaces | Rule |
|---|---|---|
| L0 — glance | Workspace home: alignment score, open drift, gate status | One number + 3 lists; everything deeper is one click |
| L1 — area | Living PRD, drift list, readiness | Full working surface; three-pane max |
| L2 — detail | Evidence inspector, finding detail, REQ detail | Right-pane drawer first; full screen only when cross-referencing |
| L3 — expert | Contract compare, federation, audit log, raw JSON | Behind tabs/ toggles; mono-dense layouts allowed |

Rules: no modal stacks; destructive ops (disconnect repo, revoke key) get confirm sheets; every L2+ view keeps a `file:line`-level citation visible — the inspector is never more than one click away.

## 4. Implemented vs proposed

| Layer | Status |
|---|---|
| Implemented | `/` single screen — spec pane + contracts pane (P); no routing, no nav rail, no auth/org context |
| Proposed P1 | Shell + nav rail + Living PRD route (`L-0`/`D0-0`) |
| Proposed P2 | Verify subtree, onboarding flow |
| Proposed P3 | Index/Ship subtrees, Connect, Admin |
| Dependency | New routes + endpoint fields need a reviewed proposal PR (`ATTESTLINE_DISCOVERY.md` §4) — engineering owns `ui/` source |

## 5. Global UI elements

| Element | Placement | Status |
|---|---|---|
| Nav rail (left, 56px icons + labels) | persistent | Designed `D0-0` |
| Top bar: org/repo/branch context + search | persistent | Designed `D0-0`; branch/commit selectors M in impl |
| Command palette `⌘K` | global overlay | Not drawn — backlog |
| Notifications | top-bar bell → drawer | Not drawn — backlog |
| Provenance footer strip | every evidence-bearing screen: `indexed at <sha>` | Spec — hard rule from guidelines §4 |

## 6. Mobile / responsive nav

| Breakpoint | Nav behavior | Evidence |
|---|---|---|
| 1440 desktop | rail + label, three-pane bodies | `D0-0` |
| 768 tablet | icon-only rail, two-pane bodies (inspector becomes overlay) | `ZN-0` |
| 390 mobile | bottom tab bar (Workspace/Verify/Ship/more), single-pane stack, sheets for detail | `KV-0` |

Mobile scope: read + triage (view drift, check gates, share readiness). Editing PRD and multi-repo admin stay desktop-first.
