# Attestline — Release Readiness UX Specification

**Status:** Design proposal — not implemented. Engine exists (`attestline release-notes`, `attestline dashboard`, `pm-ship-readiness` skill); the shipped UI has no readiness surface. Paper artboards `IY-0` (Release Readiness) and `R4-0` (Release Notes) exist; gate detail and decision history are gaps to design.
**Depends on:** `ATTESTLINE_DISCOVERY.md`, `ATTESTLINE_BRAND_GUIDELINES.md` §2/§4, `ATTESTLINE_PAPER_AUDIT.md` §2/§4, `docs/API_REFERENCE.md`, `ATTESTLINE_AI_PROVENANCE_UX.md` (generated vs. verified release content).

---

## 1. Capability truth

| Surface | Status | Evidence |
|---|---|---|
| `attestline release-notes` → `ReleaseNotesReport` (notes + scope coverage) | IU | `README.md` cmd 11; `POST /v1/release-notes` |
| `attestline dashboard` → `OrgDashboardSummary` (contracts, flags, drift, coverage, checklists) | IU | cmd 16; `GET /v1/dashboard` |
| `pm-ship-readiness` skill (gate logic, gstack `ship` adaptation) | IU | `skills/pm-ship-readiness/` |
| Release notes content is diff-grounded; narrative may be AI-assisted | IU | `R4-0` shows verified claims + labeled generated narrative |
| In-app readiness/gates/decision-history screens | M | nothing drawn beyond `IY-0`/`R4-0` |

## 2. Workflow spec

1. **Define a release candidate:** pick `base` ref + `version` (maps to `release-notes --base --version`). Candidate card shows repos in scope (multi-repo via `federate` when configured — see `ATTESTLINE_INTEGRATION_UX.md`).
2. **Readiness overview:** gates list + scope coverage matrix + open findings, grouped by requirement.
3. **Drill down:** each gate row expands to its evidence — which findings, which `file:line` citations, which data source produced the verdict.
4. **Release notes:** verified claims section (diff-derived) above generated narrative section (lavender, "Generated — unverified") per `R4-0`.
5. **Decide:** PM marks gates pass/override/waive. **Every verdict must be explainable** — a gate shows *why* it says what it says, down to citations, before any decision control is enabled.

## 3. Non-negotiable rules

- **Alignment score ≠ production readiness.** The `SpecAlignmentScore` measures spec↔contract alignment only. The UI must never imply security, test coverage, performance, compliance, or business approval from the score. Score strip renders adjacent to — never inside — the gate list, with caption "Spec alignment only."
- **Never fabricate approvals.** No gate row may display "Approved," a green tick, or a ship verdict that didn't come from a deterministic check or a recorded human decision. Absent data renders "Unverified" (steel), never implied-pass styling.
- **Every verdict explainable.** Each gate has an expandable evidence chain ending in `file:line` citations or an explicit "no data source configured" unverified state.
- **Overrides are recorded, not silent.** A waived gate keeps its original verdict visible alongside the waiver (who/when/reason).

## 4. Screen & component specs

| Surface | Paper ID | Status |
|---|---|---|
| Release Readiness (gates + coverage overview) | `IY-0` | ✅ Exists — reference layout |
| Release Notes (verified claims + labeled generated narrative) | `R4-0` | ✅ Exists — reuse for notes tab |
| Edge-case checklist gate source | `V8-0` | ✅ Exists — checklist coverage feeds a gate row |
| **MISSING: Release candidate setup** | — | Base ref / version / repo set picker; federated repo chips when multi-repo configured |
| **MISSING: Gate detail view** | — | Per-gate evidence chain: rule → findings → citations → data source + last-run timestamp |
| **MISSING: Scope coverage dedicated view** | — | Requirement × shipped diff matrix; covered/partial/uncovered chips |
| **MISSING: Decision history** | — | Append-only log of gate decisions (pass/waive/override) with actor, timestamp, reason — design only, no API exists |
| **MISSING: Readiness verdict banner** | — | Composite "N gates open / M blocking" summary; verdict text is computed, never editorialized |

## 5. States

| State | Spec |
|---|---|
| Empty | No release candidate defined → setup screen; never a default "ready" verdict |
| Loading | Per-gate skeleton; gates resolve independently as audits return |
| Partial | A gate's data source unavailable (e.g., flags not configured): row shows "Unverified — source not configured" + integration deep link |
| Error | Failed audit: gate shows error state steel/neutral; composite banner reads "cannot compute readiness" — never treats error as pass |
| Stale | Audits older than candidate head: "indexed at <commit>" label + re-run control |
| Unverified | Gate with no deterministic check behind it stays steel; AI-suggested readiness text is lavender + "Generated — unverified" |

## 6. API → UI mapping

| Endpoint / surface | UI element |
|---|---|
| `POST /v1/release-notes` → `ReleaseNotesReport` | Notes tab; verified-claims block + scope coverage matrix |
| `GET /v1/dashboard` → `OrgDashboardSummary` | Readiness overview roll-up (contracts, flags, drift, coverage, checklists) |
| `POST /v1/drift/audit` → `DriftReport` | Open/blocking findings gate rows |
| `POST /v1/flags/audit` → `FlagAuditReport` | Rollout/rollback-readiness gate row |
| `POST /v1/checklist` → `EdgeCaseChecklist` | Checklist-coverage gate row (`V8-0` rows) |
| `POST /v1/summarize` → `PMDriftSummary` | Generated release-summary text (lavender only; `offline:true` = deterministic template, still labeled) |

No endpoint exists for decision history — §4 log is a spec'd gap; engineering endpoint required before build.

## 7. Accessibility

- Gate verdicts: icon + label + evidence link; "blocking" never red-only (p-K-0 `F0-0`).
- Coverage matrix uses text chips (covered/partial/uncovered), not heat-map color alone; JetBrains Mono tabular figures for all counts/scores.
- Decision history is a semantic list with actor/timestamp/reason readable by screen reader; waiver vs. verdict are separate text fields.

## 8. Engineering dependencies

- Gate decisions/waivers need a persistence endpoint (none exists) — design assumes `POST /v1/releases/{id}/decisions` or equivalent; flag for engineering review.
- `ReleaseNotesReport` needs a provenance field separating diff-derived claims from generated narrative to render `R4-0` honestly.
- Composite readiness verdict rules (which gates count as blocking) must be defined engine-side; the UI must not invent gating logic.
