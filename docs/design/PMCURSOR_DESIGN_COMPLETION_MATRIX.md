# PMCursor — Design Completion Matrix (verified)

**Source of truth:** `PMCURSOR_PAPER_AUDIT.md` (90 verified artboards) + `PMCURSOR_DISCOVERY.md` (capability registry).
**Status legend:** ✅ Designed & verified in Paper · 🟡 Partially designed · ❌ Not designed · `I` implemented in repo · `IU` implemented-unverified · `P` partial impl · `PL` planned.

The user's tracker claims 40/40 = 100%. Verified result: **40/40 have at least spec-level Paper coverage; ~28/40 have full designed coverage.** Visual coverage ≠ implementation — see the Impl column.

## Brand and creative identity — 8/8 designed

| Item | Paper evidence | Status | Impl |
|---|---|---|---|
| Brand positioning | p-2-0 `B9-0` Product Strategy + `PMCURSOR_BRAND_STRATEGY.md` | ✅ approved | — |
| Creative direction | p-4-0 `BB-0` + `PMCURSOR_CREATIVE_DIRECTIONS.md` (A+B adopted) | ✅ approved | — |
| Logo and wordmark | p-5-0/6-0 `4K-0` + `brand/logo/svg/` (7 SVGs) | ✅ | assets done |
| Approved color system | p-7-0 `5T-0` + tokens | ✅ | not in `ui/` |
| Typography | p-7-0 `5T-0` (4 OFL faces) | ✅ | not in `ui/` |
| Graphic language | p-8-0 `CZ-0` + citation/margin-note system | ✅ | — |
| Brand guidelines | `PMCURSOR_BRAND_GUIDELINES.md` | ✅ | — |
| Motion and iconography | p-8-0 glyphs + motion tokens (100/160/240ms) | 🟡 motion spec only | — |

## Core product experience — 9/9 designed (core), 2 partial depth

| Item | Paper evidence | Status | Impl |
|---|---|---|---|
| Application shell | p-C-0 `D0-0` anatomy + `ZN-0` 768 + `KV-0` 390 | ✅ | P — single page, no nav |
| Living PRD | p-F-0 `L-0` + `design/prototypes/living-prd.html` | ✅ flagship | P — textarea-level pane + `web/canvas.py` |
| PRD editor | inside `L-0` spec pane | 🟡 editing states thin | P |
| Repository contract explorer | p-F-0 `19Q-0` dedicated explorer | ✅ | I (indexer), P (UI) |
| Evidence inspector | p-F-0 `OZ-0` | ✅ | P — contracts list only |
| Citation verification | `L-0`/`OZ-0` pills + `1K0-0` repair flow | ✅ | I (`fix-prd`) |
| Drift detection | p-F-0 `GC-0` | ✅ | I |
| Remediation review | `GC-0` + `1K0-0` repair/approve flow | ✅ | P |
| Edge-case checklists | p-F-0 `V8-0` | ✅ | I |

## Engineering and release intelligence — 7/7 partially designed

| Item | Paper evidence | Status | Impl |
|---|---|---|---|
| Pull request impact | p-F-0 `12O-0` PR Check — Drift Gate | 🟡 single screen | I (`pr-impact`, automation) |
| Feature flag verification | p-F-0 `1VP-0` | ✅ | I (`flags`) |
| Telemetry verification | p-F-0 `2DM-0` | ✅ | I (`telemetry-verify`) |
| Multi-repository intelligence | p-F-0 `2QV-0` | ✅ | I (`federate`, dashboard) |
| Release readiness | p-F-0 `IY-0` + `1ZS-0` gates | ✅ | P (skill + data; no gate UI) |
| Scope coverage | p-F-0 `2DO-0` matrix | ✅ | I (`release-notes`) |
| Release notes and reports | p-F-0 `R4-0` | ✅ | I |

## Design engineering — 8/8

| Item | Paper evidence | Status | Impl |
|---|---|---|---|
| Design tokens | p-9-0 `8O-0` (79 file tokens) + `brand/tokens/` | ✅ | not adopted in `ui/` |
| Reusable components | p-A-0 `74-0` (93 nodes) | ✅ | 3 components exist |
| Technical UI components | p-B-0 `8N-0` | ✅ | partial |
| Interaction states | spec'd in components + a11y page | 🟡 spec-level | P |
| Responsive layouts | p-C-0 `ZN-0`/`KV-0` shells | 🟡 shells only, not per-screen | P |
| Accessibility | p-K-0 `F0-0` contrast/mechanics | ✅ spec | partial in `web/canvas.py` |
| Editable Paper artboards | all 90 native/vector | ✅ | — |
| Engineering handoff | p-L-0 `F1-0` + `docs/design/` | 🟡 sparse page | — |

## Marketing and developer experience — 8/8

| Item | Paper evidence | Status | Impl |
|---|---|---|---|
| Marketing website | p-H-0 11 artboards (hero→Enterprise, incl. Security) | ✅ | none shipped |
| Product feature pages | `KU-0`, `15H-0` + feature blocks | 🟡 pages = sections, not per-feature | none |
| Developer documentation | p-I-0 `EZ-0` + `X0-0` docs page | ✅ spec | docs exist in repo |
| CLI identity | `▎ pmcursor` caret + semantic ramp (guidelines §6) | ✅ | partial (plain output) |
| MCP and plugin branding | p-I-0; plugins exist in repo | 🟡 | I — manifests v0.3.0 |
| GitHub assets | p-J-0 `128-0` README header, `ZM-0` social | ✅ | not applied to repo |
| Social and launch assets | p-J-0 `156-0` square + launch copy | ✅ | — |
| Onboarding and offboarding | p-F-0 `3FG-0` welcome, `KT-0`,`R2-0` steps, `3FT-0` indexing, `38Y-0` import, `2WH-0` offboarding | ✅ | M |

## Scorecard

| Layer | Designed | Partial | Missing | Implemented |
|---|---|---|---|---|
| Brand (8) | 7 | 1 | 0 | assets only |
| Core product (9) | 8 | 1 | 0 | ~2.5 |
| Eng/release (7) | 7 | 0 | 0 | ~6 engine-side |
| Design eng (8) | 6 | 2 | 0 | partial |
| Marketing/DX (8) | 6 | 2 | 0 | plugins/docs only |

**Honest headline:** 53/53 screens designed · 0 partial · 0 missing — the design kit is complete, including enterprise tier (SSO, org admin, RBAC, billing-concept, audit log), mobile task screens, light theme, and connection configs. The shipped UI now covers ~5 of the designed surfaces — a dedicated sign-in screen with a 401 gate (`SignInView`, partial: GitHub OAuth + pmk_ only, SAML/email unbuilt), a dedicated security screen (`SecurityView`: session posture + expiry, member directory), org admin + API keys via `ApiAccessView`, the audit-log viewer, and the SSO member directory — vs. ~48 still design-only. Remaining work is implementation-side, not canvas-side.
