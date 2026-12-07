# Attestline — Design QA Report

**Status:** QA findings, honest — applied to the verified Paper inventory (`ATTESTLINE_PAPER_AUDIT.md`, 46 artboards) and repo implementation
**Method:** checklist below run against artboard IDs + source files; no item passed on vibes.

---

## 1. Per-page findings

| Page | Finding | Severity | Action |
|---|---|---|---|
| p-5-0 `BC-0` Brand Identity | Lower ~55% of frame empty | Cosmetic | Set frame to content height |
| p-B-0 `8N-0` Technical Components | Lower half empty | Cosmetic | Same |
| p-L-0 `F1-0` Engineering Handoff | Sparse, large empty regions — handoff detail lives in `ATTESTLINE_ENGINEERING_HANDOFF.md`, not the artboard | Low | Acceptable; artboard is a pointer, doc is the spec |
| p-M-0 `F2-0` + `ZP-0` | Duplicate Direction-C archive pair (thumbnail + full) | Cosmetic | Merge or delete `F2-0` |
| p-H-0 marketing ×9 | Complete; pricing `ZO-0` must keep "Planned" state (no billing exists) | Content risk if misread | Guard in build review |
| p-C-0 shells | 768 + 390 exist but are **shells only** — no per-screen responsive specs | Gap | Draw per-screen breakpoints when built |
| p-F-0 hi-fi ×10 | `L-0` is production-grade; rest consistent but thinner | — | — |
| p-K-0 `F0-0` a11y | Ratios spec'd; **verified in repo tokens — one failing pair found** (`steel` on paper 3.50:1) | Real | See `ATTESTLINE_ACCESSIBILITY.md` §2 |
| Spec-sheet convention | Several boards leave 40–55% empty (`BC-0`, `8N-0`, `F1-0`, others) | Cosmetic | Fill-to-content pass |

## 2. Journey coverage (p-D-0 `D1-0` ×4 flows)

| Flow | Designed | Implemented |
|---|---|---|
| First audit (connect → index → drift) | ✅ `KT-0`/`R2-0` | P — `index`+`drift` wired, no onboarding UI |
| Drift triage → repair | 🟡 findings drawn; repair flow shipped as `/v1/fix-prd` + RepairView (M59) at whole-document granularity | Per-item accept/reject + Paper drawing still missing |
| Release readiness → notes | ✅ `IY-0`+`R4-0` | Engine exists, no UI |
| PR gate | ✅ `12O-0` | Engine exists (GitHub App); surface is GitHub, not in-app |
| **Offboarding / account deletion** | ❌ not drawn | No auth exists to offboard from — revisit with tenancy UI |

## 3. Responsive & states

- Breakpoints designed: 1440 / 768 / 390 — **shell anatomy only**; product screens are 1440-only. Blocker for build on any screen below `IY-0`-class density.
- Interaction states spec'd in component artboard (`74-0`) at spec level; loading/error/empty states per-screen: partial — marketing has a states table (`ATTESTLINE_MARKETING_WEBSITE.md` §6), product screens don't.

## 4. Accessibility pass/fail

| Item | Result |
|---|---|
| Token contrast, computed | ✅ all AA except `steel` on paper (3.50:1, AA-large only) — **fail for small muted text on light** |
| Never-color-alone | ✅ spec enforced in tokens (icon+label mandatory) |
| Focus/keyboard spec | ✅ spec-level; `ui/` findings table needs roving tabindex — unimplemented |
| Reduced motion | ❌ spec exists, implemented nowhere |
| Live announcements | ✅ `web/canvas.py` filters; ❌ `ui/` |
| Touch targets ≥24px | ✅ spec; unverified in shipped UI |

## 5. Claims honesty check

- Marketing artboards contain **no fabricated metrics/testimonials** — verified in audit screenshots of p-H-0 range (spot-checked pages).
- `76/100` score in `L-0` is real output of `attestline canvas` — ✅ verified by discovery run.
- Pricing numbers are spec-level and labeled "planned" — ✅ compliant only while the label survives build.

## 6. Ready-for-engineering verdict per area

| Area | Verdict |
|---|---|
| Brand identity + tokens | ✅ Ready — assets + JSON shipped |
| Marketing site | ✅ Ready to build — copy approval + domain decision pending |
| Living PRD / findings / checklist | 🟡 Ready after token PR; needs provenance field check |
| Release readiness / notes | 🟡 Ready pending `dashboard` response verification |
| Requirements table | ❌ Blocked — needs requirement-parse endpoint decision |
| Onboarding | ❌ Blocked — no auth/org surface exists; defer to tenancy UI |
| Flags / telemetry / multi-repo screens | ❌ Not designed — engines exist, nothing drawn (design backlog) |
| Citation-repair, offboarding flows | ❌ Not designed — design backlog |

## 7. Fix list (ranked, cheap→dear)

1. Delete/merge `F2-0` archive duplicate. (minutes)
2. Set spec-sheet frames to content height. (minutes)
3. Resolve `steel`-on-paper muted-text violation — token tweak or usage rule. (one edit)
4. Draw `fix-prd` repair flow (per-item accept/reject) + offboarding states. (design task — flow shipped M59, Paper drawing pending)
5. Draw flag/telemetry/federation screens on the existing kit. (design task — federation screen shipped M60; Paper drawings pending)
6. Per-screen responsive specs at 768/390. (design task, with build)

**Honest headline:** the verified design core is shippable; the failures are edge coverage (undrawn flows), one contrast pair, and the fact that "100% designed" covers ~1 implemented screen. QA passed where QA was applied — the unchecked surfaces are named, not hidden.
