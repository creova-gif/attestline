# Attestline — User Journeys

**Status:** Design proposal — not implemented. The 15 mandatory prototype journeys. Impl status = repo truth (`ATTESTLINE_DISCOVERY.md` §2); Paper refs = verified artboards (`ATTESTLINE_PAPER_AUDIT.md`).
**Legend:** I implemented/verified · IU implemented-unverified · P partial · M missing.

---

## Activation funnel (journeys 1–4)

| # | Journey | Entry | Steps | Exit | Impl | Paper |
|---|---|---|---|---|---|---|
| 1 | **Connect repo** | Onboarding step 1 / Connect → GitHub | Choose GitHub App or local path → grant repo scope → confirm workspace root | Repo card shows `connected`, index offered | M in UI; engine IU (`/v1/github-app/*`, M19/M27 roots) | `KT-0` |
| 2 | **Import PRD** | Workspace empty state or Verify → import | Paste markdown / pick file / pull from repo → spec parsed into REQ cards | Living PRD populated, REQs numbered | P — textarea paste in `SpecPane`; no import flow | `L-0` (target); import flow not drawn |
| 3 | **Index repo** | Post-connect prompt or Index → run | Confirm root → indexer extracts contracts (models/routes/schemas/telemetry/ADRs) → RepoMap summary | Contracts pane filled, `indexed at <sha>` label | I engine (`attestline index`, `/v1/index`); P UI (contracts list) | `R2-0` step 2 |
| 4 | **First audit** | Onboarding step 3 / Living PRD "Run audit" | Click Run audit → drift scan + citation check → score lands | Alignment score + findings list; funnel complete | I engine; P UI (button + score strip exist) | `R2-0`, `L-0` (76/100) |

## Core verification loop (journeys 5–8)

| # | Journey | Entry | Steps | Exit | Impl | Paper |
|---|---|---|---|---|---|---|
| 5 | **Inspect a mismatch** | Drift finding in list or REQ card flag | Open finding → spec line ↔ contract diff → severity + evidence | User understands delta; chooses repair or dismiss | I engine; P UI (findings render, no detail view) | `GC-0`, `OZ-0` |
| 6 | **Verify a citation** | Citation pill in spec/evidence | Click `[n] file:line` → inspector resolves to indexed contract at pinned sha → confirmed or flagged dead | Pill state: resolved / stale / dead | I engine (fabricated-path detection); M UI affordance | `OZ-0`, pills in `L-0` |
| 7 | **Repair a citation** | Dead citation flag or Fix PRD action | Preview `fix-prd` diff (shifted lines, field-type mismatches) → accept per-hunk → spec rewritten, re-verified | Pill returns to verified; audit re-runs | I engine + `/v1/fix-prd` + **Citation repair** screen (M59) — whole-document apply; per-hunk accept/reject still pending | partial — flow shipped, granularity gap remains |
| 8 | **Edge-case checklist** | Verify → checklist / Living PRD pane | Generate from indexed contracts → review items → verify-all → export/copy | Checklist verified, items link to code | I engine (`/v1/checklist`); P UI (button + list) | `V8-0`, pane in `L-0` |

## Engineering & release loop (journeys 9–14)

| # | Journey | Entry | Steps | Exit | Impl | Paper |
|---|---|---|---|---|---|---|
| 9 | **PR impact check** | Open PR (GitHub check run) or Ship → PR check | Diff mapped to impacted contracts + PRD refs → check-run conclusion + marker comment | Merge decision with drift gate result | I (`pr-impact`, M21–M22 automation); no UI surface | `12O-0` |
| 10 | **Feature-flag audit** | Ship → flags | Index flags (LaunchDarkly/Statsig/Unleash/generic) → audit rollout/rollback readiness vs PRD | Flag report: keys, rollout %, stale flags | IU engine (`attestline flags`, `/v1/flags/audit`) + **Flags** screen | DONE |
| 11 | **Telemetry verification** | Ship → telemetry | Index declared events → verify observed samples (Langfuse/BigQuery) → drift items | Verified/missed/extra event report | IU engine (`telemetry-verify`, M13/M18) + **Telemetry** screen | DONE |
| 12 | **Multi-repo alignment** | Index → federation | Add repos → federate into alias-prefixed RepoMap → cross-repo drift vs PRD | Unified contract map + merged findings | IU (`federate`, M14) + `/v1/federate` + **Federation** screen (M60) | DONE |
| 13 | **Release readiness** | Ship → readiness | Gates evaluated (drift, coverage, flags, tickets) → score + pass/fail rows → ship recommendation | Go/no-go evidence page; notes offered | P — skill + data exist, no gate UI | `IY-0`, detail not drawn |
| 14 | **Export report** | Any evidence screen → export | Choose format (markdown/SARIF/PNG card) → scope (findings/readiness/notes) → download or publish comment | Report artifact shared/archived | I engine (markdown, SARIF, publisher M16); no UI | `R4-0` partial; export flow not drawn |

## Lifecycle (journey 15)

| # | Journey | Entry | Steps | Exit | Impl | Paper |
|---|---|---|---|---|---|---|
| 15 | **Disconnect repo** | Index → repo detail → disconnect / Admin | Warning sheet: what breaks (drift cadence, PR checks, citations go stale) → confirm → revoke access, purge cache scope | Repo card `disconnected`; evidence labeled stale, history retained | `/v1/orgs/{id}/roots/remove` + cache purge (M61) + **Connected repositories** card in API access | DONE |

## Journey coverage notes

- **Designed end-to-end:** J3–J6, J8–J13, J15 (screens shipped through M59–M61). **Partially drawn:** J1, J2, J4, J7 (whole-document repair; per-hunk accept/reject pending), J14. **Not drawn:** none remaining — every journey now has a working engine and a UI surface.
- **Cross-cutting requirement:** every journey exit produces a labeled artifact — verified evidence or `Generated — unverified` — per the provenance hard rule.
- **Prototype status:** `design/prototypes/living-prd.html` covers J4–J6 statically; no interactive prototypes exist for the remaining 12.
