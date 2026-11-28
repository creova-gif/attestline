# PMCursor — Screen Inventory (brief's 53 screens)

**Status:** Design proposal — not implemented. Mapping of the brief's 53-screen inventory to verified Paper artboards (`PMCURSOR_PAPER_AUDIT.md`) + repo implementation (`PMCURSOR_DISCOVERY.md`).
**Legend:** Design = ✅ Designed · 🟡 Partial · ❌ Missing. Impl = I / IU / P / M / —.
**Headline:** 13 designed · 6 partial · 34 missing. Implemented UI = 1 screen (`page.tsx`); everything below is design coverage, not software readiness.

---

## 1. Shell & global (8)

| # | Screen | Artboard | Design | Impl |
|---|---|---|---|---|
| 1 | App shell — desktop 1440 | `D0-0` (p-C-0) | ✅ | P — single page, no nav |
| 2 | App shell — tablet 768 | `ZN-0` | ✅ | M |
| 3 | App shell — mobile 390 | `KV-0` | ✅ | M |
| 4 | Workspace / project dashboard | — | ❌ | M (`GET /v1/dashboard` IU) |
| 5 | Global search | — | ❌ | M |
| 6 | Command palette | — | ❌ | M |
| 7 | Notifications center | — | ❌ | M |
| 8 | Empty / loading / error states | spec-level in `74-0` | 🟡 | P |

## 2. Onboarding & access (5)

| # | Screen | Artboard | Design | Impl |
|---|---|---|---|---|
| 9 | Onboarding 1 — connect repo | `KT-0` (p-F-0) | ✅ | M |
| 10 | Onboarding 2–3 — index → first audit | `R2-0` | ✅ | M |
| 11 | Sign-in / auth | — | ❌ | M (server-injected token only) |
| 12 | Org / workspace switcher | — | ❌ | M (org registry engine IU) |
| 13 | Offboarding — disconnect repo | — | ❌ | M (engine: scoped cache clear, root revoke) |

## 3. Verify (12)

| # | Screen | Artboard | Design | Impl |
|---|---|---|---|---|
| 14 | Living PRD workspace | `L-0` (p-F-0) | ✅ flagship | P — the one shipped screen |
| 15 | PRD editor states | inside `L-0` | 🟡 | P — textarea only |
| 16 | PRD import flow | — | ❌ | P — paste only |
| 17 | Requirements table | `R3-0` | ✅ | M |
| 18 | Requirement detail | — | ❌ | M |
| 19 | Drift findings list | `GC-0` | ✅ | P — findings render |
| 20 | Drift finding detail / remediation | inside `GC-0` | 🟡 | M |
| 21 | Evidence inspector | `OZ-0` | ✅ | P — read-only contracts list |
| 22 | Citation verification detail | `OZ-0`/pills in `L-0` | 🟡 | I engine; no UI affordance |
| 23 | Citation repair flow | — | ❌ | I engine (`fix-prd`); top gap |
| 24 | Edge-case checklist | `V8-0` | ✅ | P — button + list |
| 25 | Verification history | — | ❌ | M |

## 4. Index (6)

| # | Screen | Artboard | Design | Impl |
|---|---|---|---|---|
| 26 | Repository list | — | ❌ | M |
| 27 | Repository detail + index runs | — | ❌ | M |
| 28 | Contract explorer | `L-0` API surface + ContractsPane | 🟡 | P — list, no dedicated explorer |
| 29 | Contract comparison | — | ❌ | M |
| 30 | ADR explorer | — | ❌ | I engine (ADRs indexed) |
| 31 | Multi-repo alignment | — | ❌ | IU (`federate`) |

## 5. Ship (9)

| # | Screen | Artboard | Design | Impl |
|---|---|---|---|---|
| 32 | Release readiness | `IY-0` | ✅ | P — skill + data, no gate UI |
| 33 | Release gate checklist detail | — | ❌ | P engine |
| 34 | Scope coverage matrix | inside `IY-0`/`R4-0` | 🟡 | I (`release-notes` coverage) |
| 35 | Release notes | `R4-0` | ✅ | I engine |
| 36 | PR check — drift gate | `12O-0` | ✅ | I (`pr-impact` + M21–M22 automation) |
| 37 | Feature-flag verification | — | ❌ | IU (`flags`) |
| 38 | Telemetry verification | — | ❌ | IU (`telemetry-verify`) |
| 39 | Report export | — | ❌ | I engine (md/SARIF) |
| 40 | Publish & share (PR/Linear/Jira comments) | — | ❌ | I engine (M16 publisher) |

## 6. Connect (6)

| # | Screen | Artboard | Design | Impl |
|---|---|---|---|---|
| 41 | Integrations overview | — | ❌ | M |
| 42 | GitHub App install | — | ❌ | IU (M19 manifest/conversions) |
| 43 | Linear connection | — | ❌ | IU (`ticket-sync`, webhooks) |
| 44 | Jira connection | — | ❌ | IU (webhooks) |
| 45 | MCP configuration | — | ❌ | IU (MCP server, M12) |
| 46 | Webhooks configuration | — | ❌ | IU (`/v1/webhooks/*`) |

## 7. Admin (7)

| # | Screen | Artboard | Design | Impl |
|---|---|---|---|---|
| 47 | Org / admin settings | — | ❌ | IU (OrgRegistry, M23) |
| 48 | Members & roles | — | ❌ | M |
| 49 | API keys | — | ❌ | IU (`pmk_*` keys, M23) |
| 50 | Security & privacy | — | ❌ | IU (audit events, rate limits) |
| 51 | Audit log viewer | — | ❌ | I engine (`pmcursor.audit` log) |
| 52 | Billing & subscription | — | ❌ | in flight (billing/accounts layer) |
| 53 | Preferences (theme, notifications) | — | ❌ | M |

## 8. Scorecard

| Section | Designed | Partial | Missing | Impl coverage |
|---|---|---|---|---|
| Shell & global (8) | 3 | 1 | 4 | 1 partial |
| Onboarding & access (5) | 2 | 0 | 3 | 0 |
| Verify (12) | 5 | 3 | 4 | ~5 partial |
| Index (6) | 0 | 1 | 5 | 1 partial + 2 engine |
| Ship (9) | 3 | 1 | 5 | 4 engine-side |
| Connect (6) | 0 | 0 | 6 | 5 engine IU |
| Admin (7) | 0 | 0 | 7 | 4 engine IU |
| **Total (53)** | **13** | **6** | **34** | **1 shipped screen** |

*(Designed/partial counts include spec-level artboards; see per-row flags. Missing = no artboard.)*

## 9. Out of scope of the 53 (covered elsewhere)

- Marketing site: 9 artboards on p-H-0 (`8P-0` Hero → `16D-0` FAQ) — all ✅ designed, none shipped.
- Social/launch: p-J-0 (`8Q-0`, `ZM-0`, `128-0`, `156-0`) — ✅ rendered.
- Supporting spec pages: journeys `D1-0`, wireframes `D2-0`, prototypes `EY-0`/`13P-0`, docs `EZ-0`, a11y `F0-0`, handoff `F1-0`, archives `F2-0`/`ZP-0`.

## 10. Highest-value missing screens (design backlog)

1. Citation repair flow (#23) — engine ships, story is the differentiator.
2. Flags (#37), telemetry (#38), multi-repo (#31) — engines done, zero visuals; unlocks dashboards.
3. Integration detail (#42–#46) — required for SaaS onboarding to function.
4. Workspace dashboard (#4) — the L0 landing for the $29–49/seat buyer.
5. Admin + billing (#47–#53) — gates the Team SaaS launch.
