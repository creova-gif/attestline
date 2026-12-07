# Attestline — AI Provenance UX Specification

**Status:** Design proposal — partially specified in Paper (`8N-0` provenance states, `L-0` lavender AI card); the shipped UI implements none of it. This doc is the interaction contract behind Brand Guidelines §4 — the system's core differentiator, so its rules are binding on every other UX spec.
**Depends on:** `ATTESTLINE_BRAND_GUIDELINES.md` §2/§4 (hard rule), `ATTESTLINE_DISCOVERY.md` §3 (anti-hallucination is the product), `ATTESTLINE_PAPER_AUDIT.md` §2–3, `docs/API_REFERENCE.md` (`/v1/summarize` provenance).

---

## 1. Why this exists

Attestline's eval targets are *0 fabricated `file:line` paths* and ≥85% drift recall. If generated content ever looks like verified evidence, the product's claim collapses. Provenance is therefore a **type system for rendered content**, not a styling preference.

## 2. Provenance classes

Six classes, each with fixed chrome — icon + label + container + color, never color alone:

| Class | Source | Chrome | Label |
|---|---|---|---|
| Deterministic engine output | Indexer/drift/pr-impact/flags/telemetry — AST-derived, reproducible | Hairline card, phosphor tick, mono citation pill `file:line` | "Verified" or "Computed" |
| Verified code evidence | A `file:line` citation the engine confirmed exists | Citation pill + phosphor tick; click → Evidence Inspector (`OZ-0`) | path:line is the label |
| AI-generated narrative | `/v1/summarize` w/ `attestline[llm]`, remediation text, generated sections | **Lavender left-rule container** (`#C4B5FD`/`#6D4BD0`) | "Generated — unverified" (persistent, not a tooltip) |
| Proposed remediation | AI/LLM-suggested fix inside drift comment or finding | Lavender card + diff-style proposed change; citations inside styled *unresolved* | "Proposed — unverified" |
| Human-approved | Content a named user confirmed (e.g., accepted remediation) | Verified card + actor/timestamp line | "Approved by <user> at <time>" |
| Simulated / demo | Seed fixtures, screenshots, onboarding samples | Steel container + dashed border | "Simulated" |
| Stale | Any of the above whose index predates current head | Same class chrome, desaturated to steel | "indexed at <commit>" |

AI citations are unresolved by default: a `file:line` inside lavender chrome is *unverified* until the engine re-checks it, at which point that citation alone upgrades to a phosphor pill — the surrounding narrative stays lavender.

## 3. Where AI appears (bounded inventory — never a generic chatbot)

| Surface | AI content | Supporting repo context shown |
|---|---|---|
| Drift explanations | `POST /v1/summarize` → `PMDriftSummary` (Claude when `ANTHROPIC_API_KEY` + `attestline[llm]`; deterministic template otherwise — both labeled; ship rec + risk lists are always deterministic and keep verified chrome) | The `DriftReport` findings + `file:line` citations it summarizes |
| Remediation proposals | Suggested spec/code edits on a finding; `<!-- attestline-drift -->` comment remediation section | The finding's diff + contract card it proposes to change |
| Release summaries | Narrative section of `ReleaseNotesReport` (`R4-0`) | Verified diff-grounded claims directly above it |
| Edge-case checklists | `V8-0` generated rows ("verify-all" re-checks each item against the index) | Contract citations per checklist item |
| PRD refinement | Proposed rewrites of drifted spec lines (design-stage; `fix-prd` itself is deterministic repair) | Current spec line + the contract it should cite |

No free-form prompt box exists anywhere in the spec. AI output is always scoped to a finding/release/checklist, always adjacent to the deterministic evidence it derives from, and always shows what it derived from.

## 4. Interaction rules

- **Uncertainty is shown, not smoothed.** Generated text includes a one-line basis ("summarized from 6 findings, index at <commit>"); low-confidence proposals say so in text, not opacity tricks.
- **Accept flows are explicit.** Applying a remediation/summary is a button ("Apply as edit" / "Copy into PRD") that transitions the item to Human-approved — it never silently becomes verified; approval records actor + time.
- **Re-verification is first-class.** Every generated item offers "Verify" (e.g., `V8-0` verify-all, citation re-check); results upgrade individual citations only.
- **Copy boundary preserved.** Lavender chrome + label must survive export (release notes, PR comments, clipboard) as a textual marker, since color won't.

## 5. Screen/component specs

| Surface | Paper ID | Status |
|---|---|---|
| Provenance state set (evidence card, AI treatment, score badge) | `8N-0` | ✅ Exists — component source of truth |
| AI card in context | `L-0` | ✅ Exists — GENERATED—UNVERIFIED card in evidence pane |
| Accessibility mechanics (state = mark + color) | `F0-0` | ✅ Exists |
| **MISSING: Provenance inspector** | — | Popover on any content block: class, source (engine/tool/model+`offline` flag), generated-at, index commit, verify action |
| **MISSING: Accept/approve transition states** | — | Proposed → human-approved animation + actor line |
| **MISSING: Export-marker spec** | — | How lavender content serializes to Markdown comments/notes exports |

## 6. States

| State | Spec |
|---|---|
| Loading | Generation in flight: lavender skeleton, never renders partial text as verified |
| Error | LLM unavailable → deterministic template fallback shown, still lavender-labeled ("Generated — template"); not an error toast hiding the content |
| Unverified | Default for all generated items; steel + label |
| Stale | Index behind head: "indexed at <commit>" appended to the provenance line |
| Offline/deterministic | `offline:true` summaries labeled "Generated — deterministic template," distinguishing template from model output |

## 7. API → UI mapping

| Endpoint / field | UI element |
|---|---|
| `POST /v1/summarize` → `PMDriftSummary` (`offline` flag) | Generated narrative card + provenance inspector source line |
| `DriftReport` / `PRImpactReport` findings | Verified evidence cards feeding every AI surface's context block |
| `POST /v1/checklist` → `EdgeCaseChecklist` | `V8-0` generated rows + per-item verify |
| `POST /v1/release-notes` → `ReleaseNotesReport` | Verified-claims vs. generated-narrative split (`R4-0`) |
| `<!-- attestline-drift -->` comment remediation | Proposed-remediation chrome in GitHub surface (`12O-0` context) |

## 8. Accessibility

- Provenance is announced in accessible names ("generated content, unverified") — never by lavender color alone (p-K-0 `F0-0`).
- Verify/apply controls are real buttons with `:focus-visible` phosphor rings; the inspector popover is keyboard-dismissable (`Esc`).
- Semantic ramp pairs icon + label for all six classes; simulated/stale use border-style + label, not only desaturation.

## 9. Engineering dependencies

- Responses need explicit provenance fields (`generated_by`, `offline`, `model`, `index_commit`) to populate the inspector — flag for engineering review.
- Human-approval persistence (actor/timestamp on accepted AI items) has no endpoint; spec'd as a gap alongside release decision history.
- Citation re-verification of AI-emitted `file:line`s requires an engine pass (the eval's fabrication detector); "Verify" buttons are inert until exposed via API.
