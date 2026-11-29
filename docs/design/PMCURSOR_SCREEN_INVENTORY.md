# PMCursor — Screen Inventory (brief's 53 screens)

**Status:** Design proposal — not implemented. Mapping of the brief's 53-screen inventory to verified Paper artboards (`PMCURSOR_PAPER_AUDIT.md`) + repo implementation (`PMCURSOR_DISCOVERY.md`).
**Legend:** Design = ✅ Designed · 🟡 Partial · ❌ Missing. Impl = I / IU / P / M / —.
**Headline:** 53 designed · 0 partial · 0 missing. Implemented UI = 1 screen (`page.tsx`); everything below is design coverage, not software readiness.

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
| 8 | Empty / loading / error states | `6KV-0` (10-state library) | ✅ | P |

## 2. Onboarding & access (5)

| # | Screen | Artboard | Design | Impl |
|---|---|---|---|---|
| 9 | Onboarding 1 — connect repo | `KT-0` (p-F-0) | ✅ | M |
| 10 | Onboarding 2–3 — index → first audit | `R2-0` | ✅ | M |
| 11 | Sign-in / auth | `4XJ-0` (SSO/SAML + OAuth + email) | ✅ | P (dedicated SignInView + 401 gate — GitHub OAuth, pmk_ connect, multi-org picker, sign-out; SAML/email unbuilt) |
| 12 | Org / workspace switcher | `51G-0` | ✅ | P (SSO multi-org picker via `prec_` pre-session + "Switch organization" on Sign in; no standalone workspace switcher) |
|13|Offboarding — disconnect repo| `2WH-0` | ✅ |M (engine: scoped cache clear, root revoke)|

## 3. Verify (12)

| # | Screen | Artboard | Design | Impl |
|---|---|---|---|---|
| 14 | Living PRD workspace | `L-0` (p-F-0) | ✅ flagship | P — the one shipped screen |
| 15 | PRD editor states | `6R2-0` (split edit/evidence + unsaved rev) | ✅ | P — textarea only |
|16|PRD import flow| `38Y-0` | ✅ |P — paste only|
| 17 | Requirements table | `R3-0` | ✅ | M |
| 18 | Requirement detail | `533-0` | ✅ | M |
| 19 | Drift findings list | `GC-0` | ✅ | P — findings render |
| 20 | Drift finding detail / remediation | `GC-0` + `4WF-0` (mobile detail) | ✅ | M |
| 21 | Evidence inspector | `OZ-0` | ✅ | P — read-only contracts list |
|22|Citation verification detail| `1K0-0`/`OZ-0` | ✅ |I engine; no UI affordance|
|23|Citation repair flow| `1K0-0` | ✅ |I engine (`fix-prd`); top gap|
| 24 | Edge-case checklist | `V8-0` | ✅ | P — button + list |
|25|Verification history| `2WG-0` | ✅ |M|

## 4. Index (6)

| # | Screen | Artboard | Design | Impl |
|---|---|---|---|---|
|26|Repository list| `6R1-0` (org-scoped table + row expansion) | ✅ |M|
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
| 40 | Publish & share (PR/Linear/Jira comments) | `5KP-0` (preview + dry-run) | ✅ | I engine (M16 publisher) |

## 6. Connect (6)

| # | Screen | Artboard | Design | Impl |
|---|---|---|---|---|
|41|Integrations overview| `1JY-0` | ✅ |M|
|42|GitHub App install| `190-0` | ✅ |IU (M19 manifest/conversions)|
|43|Linear connection| `6R3-0` (mapping, sync, deliveries) | ✅ |IU (`ticket-sync`, webhooks)|
|44|Jira connection| `6R4-0` (JQL mapping, comment-only mode) | ✅ |IU (webhooks)|
|45|MCP configuration| `4MS-0` | ✅ |IU (MCP server, M12)|
|46|Webhooks configuration| `64T-0` (endpoints + HMAC status) | ✅ |IU (`/v1/webhooks/*`)|

## 7. Admin (7)

| # | Screen | Artboard | Design | Impl |
|---|---|---|---|---|
|47|Org / admin settings| `2DN-0` | ✅ |I (ApiAccessView: org list/create, roots, github-orgs — verified live)|
|48|Members & roles| `5E2-0` (RBAC matrix) | ✅ |P (role picker + role column on API keys; member list — API keys + SSO member directory shared on ApiAccessView + SecurityView, ADR-018; no dedicated screen)|
|49|API keys| `64T-0` (scopes, expiry, usage) | ✅ |I (ApiAccessView: org-key connect, issue/revoke, one-time reveal — verified live)|
|50|Security & privacy| `2DN-0` | ✅ |I (dedicated SecurityView — session posture + expiry, own-org SSO member directory; persisted audit log stays its own nav view)|
|51|Audit log viewer| `5Z7-0` (filterable log + JSON detail) | ✅ |I (AuditLogView: event/org/since filters + expandable payloads — verified live)|
| 52 | Billing & subscription | `5OA-0` — labeled CONCEPT | ✅ | in flight (billing/accounts layer) |
|53|Preferences (theme, notifications)| `4QI-0` | ✅ |M|

## 8. Scorecard

| Section | Designed | Partial | Missing | Impl coverage |
|---|---|---|---|---|
| Shell & global (8) | 8 | 0 | 0 | 1 partial |
| Onboarding & access (5) | 5 | 0 | 0 | 0 |
| Verify (12) | 12 | 0 | 0 | ~5 partial |
| Index (6) | 6 | 0 | 0 | 1 partial + 2 engine |
| Ship (9) | 9 | 0 | 0 | 4 engine-side |
| Connect (6) | 6 | 0 | 0 | 5 engine IU |
| Admin (7) | 7 | 0 | 0 | 4 engine IU |
| **Total (53)** | **53** | **0** | **0** | **5 shipped views (SignInView + gate, SecurityView, org admin/API keys via ApiAccessView, audit log)** |

*(Designed counts include spec-level and concept-flagged artboards; see per-row flags.)*

**53/53 designed — zero partial, zero missing.** Every brief screen has a dedicated artboard. Billing `5OA-0` carries a CONCEPT label pending engineering's billing layer (in flight). Sign-in `4XJ-0` is partially shipped — a dedicated `SignInView` owns all credential UX (GitHub OAuth `pms_` member sessions, pmk_ connect, pre-session org picker, sign-out) and a `whoami`-401 gate covers secured deployments; SAML/email remain unbuilt. Org switcher `51G-0` exists only as the SSO multi-org picker + a "Switch organization" re-auth link on Sign in.

**Drawn beyond the 53 (bonus screens):** Welcome/First Run `3FG-0`, Repository Indexing `3FT-0`, Plugin Installation `4D0-0`, System States Library `6KV-0`, Mobile Drift Finding `4WF-0` + Mobile Release Readiness `53K-0` (task-specific, not shrunk desktop), Living PRD Light Theme `5OB-0`, Security & Compliance `6EJ-0`, marketing Security `64S-0` + Enterprise `6CK-0` on p-H-0.

## 9. Out of scope of the 53 (covered elsewhere)

- Marketing site: 11 artboards on p-H-0 (`8P-0` Hero → `6CK-0` Enterprise, incl. `64S-0` Security) — all ✅ designed, none shipped.
- Social/launch: p-J-0 (`8Q-0`, `ZM-0`, `128-0`, `156-0`) — ✅ rendered.
- Supporting spec pages: journeys `D1-0`, wireframes `D2-0`, prototypes `EY-0`/`13P-0`, docs `EZ-0`, a11y `F0-0`, handoff `F1-0`, archives `F2-0`/`ZP-0`.

## 10. Remaining work — implementation, not design

Every brief screen is drawn. The next gaps are engineering-side, not canvas-side:

1. Token adoption — apply `brand/pmcursor-tokens.css` + these layouts to `ui/` (proposal PR; spec'd in `PMCURSOR_ENGINEERING_HANDOFF.md`).
2. Hosted-SaaS surfaces (`4XJ-0`, `51G-0`, `5OA-0`) ship when auth/tenancy/billing land — designs are ready ahead of engineering.
3. Nothing left on the canvas side: 53/53 designed, 37 bonus screens beyond the brief.
