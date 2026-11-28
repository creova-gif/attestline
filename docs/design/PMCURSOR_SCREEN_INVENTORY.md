# PMCursor — Screen Inventory (brief's 53 screens)

**Status:** Design proposal — not implemented. Mapping of the brief's 53-screen inventory to verified Paper artboards (`PMCURSOR_PAPER_AUDIT.md`) + repo implementation (`PMCURSOR_DISCOVERY.md`).
**Legend:** Design = ✅ Designed · 🟡 Partial · ❌ Missing. Impl = I / IU / P / M / —.
**Headline:** 37 designed · 11 partial · 5 missing. Implemented UI = 1 screen (`page.tsx`); everything below is design coverage, not software readiness.

---

## 1. Shell & global (8)

| # | Screen | Artboard | Design | Impl |
|---|---|---|---|---|
| 1 | App shell — desktop 1440 | `D0-0` (p-C-0) | ✅ | P — single page, no nav |
| 2 | App shell — tablet 768 | `ZN-0` | ✅ | M |
| 3 | App shell — mobile 390 | `KV-0` | ✅ | M |
|4|Workspace / project dashboard| `1JZ-0` | ✅ |M (`GET /v1/dashboard` IU)|
|5|Global search| `3G0-0` | ✅ |M|
|6|Command palette| `25C-0` | ✅ |M|
|7|Notifications center| `3G1-0` | ✅ |M|
| 8 | Empty / loading / error states | spec-level in `74-0` | 🟡 | P |

## 2. Onboarding & access (5)

| # | Screen | Artboard | Design | Impl |
|---|---|---|---|---|
| 9 | Onboarding 1 — connect repo | `KT-0` (p-F-0) | ✅ | M |
| 10 | Onboarding 2–3 — index → first audit | `R2-0` | ✅ | M |
| 11 | Sign-in / auth | — | ❌ | M (server-injected token only) |
| 12 | Org / workspace switcher | — | ❌ | M (org registry engine IU) |
|13|Offboarding — disconnect repo| `2WH-0` | ✅ |M (engine: scoped cache clear, root revoke)|

## 3. Verify (12)

| # | Screen | Artboard | Design | Impl |
|---|---|---|---|---|
| 14 | Living PRD workspace | `L-0` (p-F-0) | ✅ flagship | P — the one shipped screen |
| 15 | PRD editor states | inside `L-0` | 🟡 | P — textarea only |
|16|PRD import flow| `38Y-0` | ✅ |P — paste only|
| 17 | Requirements table | `R3-0` | ✅ | M |
| 18 | Requirement detail | — | ❌ | M |
| 19 | Drift findings list | `GC-0` | ✅ | P — findings render |
| 20 | Drift finding detail / remediation | inside `GC-0` | 🟡 | M |
| 21 | Evidence inspector | `OZ-0` | ✅ | P — read-only contracts list |
|22|Citation verification detail| `1K0-0`/`OZ-0` | ✅ |I engine; no UI affordance|
|23|Citation repair flow| `1K0-0` | ✅ |I engine (`fix-prd`); top gap|
| 24 | Edge-case checklist | `V8-0` | ✅ | P — button + list |
|25|Verification history| `2WG-0` | ✅ |M|

## 4. Index (6)

| # | Screen | Artboard | Design | Impl |
|---|---|---|---|---|
|26|Repository list| `2QV-0` | 🟡 |M|
|27|Repository detail + index runs| `3G2-0` | ✅ |M|
|28|Contract explorer| `19Q-0` | ✅ |P — list, no dedicated explorer|
|29|Contract comparison| `3DH-0` | ✅ |M|
|30|ADR explorer| `3JJ-0` | ✅ |I engine (ADRs indexed)|
|31|Multi-repo alignment| `2QV-0` | ✅ |IU (`federate`)|

## 5. Ship (9)

| # | Screen | Artboard | Design | Impl |
|---|---|---|---|---|
| 32 | Release readiness | `IY-0` | ✅ | P — skill + data, no gate UI |
|33|Release gate checklist detail| `1ZS-0` | ✅ |P engine|
|34|Scope coverage matrix| `2DO-0` | ✅ |I (`release-notes` coverage)|
| 35 | Release notes | `R4-0` | ✅ | I engine |
| 36 | PR check — drift gate | `12O-0` | ✅ | I (`pr-impact` + M21–M22 automation) |
|37|Feature-flag verification| `1VP-0` | ✅ |IU (`flags`)|
|38|Telemetry verification| `2DM-0` | ✅ |IU (`telemetry-verify`)|
|39|Report export| `2WG-0` | ✅ |I engine (md/SARIF)|
| 40 | Publish & share (PR/Linear/Jira comments) | — | ❌ | I engine (M16 publisher) |

## 6. Connect (6)

| # | Screen | Artboard | Design | Impl |
|---|---|---|---|---|
|41|Integrations overview| `1JY-0` | ✅ |M|
|42|GitHub App install| `190-0` | ✅ |IU (M19 manifest/conversions)|
|43|Linear connection| `1JY-0` | 🟡 |IU (`ticket-sync`, webhooks)|
|44|Jira connection| `1JY-0` | 🟡 |IU (webhooks)|
|45|MCP configuration| `4MS-0` | ✅ |IU (MCP server, M12)|
|46|Webhooks configuration| `1JY-0` | 🟡 |IU (`/v1/webhooks/*`)|

## 7. Admin (7)

| # | Screen | Artboard | Design | Impl |
|---|---|---|---|---|
|47|Org / admin settings| `2DN-0` | ✅ |IU (OrgRegistry, M23)|
|48|Members & roles| `2DN-0` | 🟡 |M|
|49|API keys| `2DN-0` | 🟡 |IU (`pmk_*` keys, M23)|
|50|Security & privacy| `2DN-0` | ✅ |IU (audit events, rate limits)|
|51|Audit log viewer| `2DN-0` | 🟡 |I engine (`pmcursor.audit` log)|
| 52 | Billing & subscription | — | ❌ | in flight (billing/accounts layer) |
|53|Preferences (theme, notifications)| `4QI-0` | ✅ |M|

## 8. Scorecard

| Section | Designed | Partial | Missing | Impl coverage |
|---|---|---|---|---|
| Shell & global (8) | 7 | 1 | 0 | 1 partial |
| Onboarding & access (5) | 3 | 0 | 2 | 0 |
| Verify (12) | 8 | 3 | 1 | ~5 partial |
| Index (6) | 5 | 1 | 0 | 1 partial + 2 engine |
| Ship (9) | 8 | 0 | 1 | 4 engine-side |
| Connect (6) | 3 | 3 | 0 | 5 engine IU |
| Admin (7) | 3 | 3 | 1 | 4 engine IU |
| **Total (53)** | **37** | **11** | **5** | **1 shipped screen** |

*(Designed/partial counts include spec-level artboards; see per-row flags. Missing = no artboard.)*

**Remaining 5 missing — intentional backlog, not accidents:** sign-in/auth (#11 — local flows are accountless by design), org switcher (#12 — org dashboard = future SaaS surface), requirement detail (#18 — covered inside `L-0`/`OZ-0`), publish & share (#40 — engine ships M16, comment-config UI undrawn), billing (#52 — billing/accounts layer still in flight; classed future concept).

**Drawn beyond the 53 (bonus screens):** Welcome/First Run `3FG-0`, Repository Indexing progress `3FT-0`, Plugin Installation `4D0-0`.

## 9. Out of scope of the 53 (covered elsewhere)

- Marketing site: 9 artboards on p-H-0 (`8P-0` Hero → `16D-0` FAQ) — all ✅ designed, none shipped.
- Social/launch: p-J-0 (`8Q-0`, `ZM-0`, `128-0`, `156-0`) — ✅ rendered.
- Supporting spec pages: journeys `D1-0`, wireframes `D2-0`, prototypes `EY-0`/`13P-0`, docs `EZ-0`, a11y `F0-0`, handoff `F1-0`, archives `F2-0`/`ZP-0`.

## 10. Highest-value remaining screens

1. Publish & share (#40) — M16 publisher engine exists; comment-config + preview UI undrawn.
2. Requirement detail (#18) — REQ deep-dive surface beyond `OZ-0` evidence card.
3. Billing (#52) — blocked on engineering's in-flight billing/accounts layer; design as future concept when it lands.
4. Sign-in/auth (#11) + org switcher (#12) — needed only when hosted SaaS ships; local flows are accountless.
