# Attestline — Drift Detection UX Specification

**Status:** Design proposal — partially implemented. Shipped today: `SpecPane.tsx` renders `DriftReport.findings` in a severity-sorted table with remediation text — no overview, no detail view, no filters, no persistence. Paper's `GC-0` artboard is the verified visual target.
**Depends on:** `ATTESTLINE_DISCOVERY.md`, `ATTESTLINE_BRAND_GUIDELINES.md`, `ATTESTLINE_PAPER_AUDIT.md`, `ATTESTLINE_EVIDENCE_INSPECTOR_UX.md`, `docs/API_REFERENCE.md`
**Paper:** `GC-0` (Drift Findings, p-F-0); related gate surface `12O-0` (PR Check — Drift Gate).

---

## 1. Purpose

Drift findings are the product's core output: a deterministic comparison of what the spec *declares* against what the index *observes*. The surface must keep the honest distinction — deterministic engine output gets verified styling; LLM narrative gets lavender "Generated — unverified" — and must never let a user "resolve" a finding without a fresh audit.

## 2. Anatomy

|| Region | Contents |
|---|---|---|
|| Audit context header | PRD path, repo, branch/commit, audit timestamp, `X-Request-ID`; status chip (`DONE` / `DONE_WITH_CONCERNS` / `BLOCKED` / `NEEDS_CONTEXT`) |
|| Overview strip | alignment mini-score + denominator, `fabricated_citations_count` (blocking badge when >0), severity counts (critical/high/medium/low), category counts |
|| Findings list | severity-sorted rows (shipped `SEVERITY_ORDER`): severity badge, category, `spec_reference`, `code_citation` pill, message |
|| Detail pane | expected↔observed comparison, remediation, linked evidence card, actions |

**Expected ↔ observed** (detail pane): left = spec claim (`spec_reference`, quoted spec text), right = observed contract (evidence card at `code_citation`). Mismatch categories render as diffs — `type_mismatch` `str → int`, `method_mismatch` `GET → POST`. Expected/observed fields don't exist as structured data today (gap, §6) — derive from `message`/`remediation` client-side until the API supplies them.

## 3. Deterministic vs inferred

- `DriftFinding` fields (severity, category, citation, message, remediation) are deterministic engine output → verified styling.
- `POST /v1/summarize` narrative: LLM-authored → lavender + "Generated — unverified"; when `offline`/`attestline[llm]` absent the deterministic template still gets verified styling. Ship recommendation + risk lists are always deterministic → never lavender.
- Severity is computed, never vibes: the UI must not re-rank findings; sort order is display-only.

## 4. Remediation loop: suggest → review → re-verify

1. `finding.remediation` is a *suggestion*, never applied.
2. Citation-class findings route to the repair flow (`ATTESTLINE_EVIDENCE_INSPECTOR_UX.md` §4 — original → proposed → inspect → approve; never silently modifies the spec). Contract-class findings route to spec edit or code change outside this surface.
3. **Re-verify is the only resolution.** A finding clears only when a fresh `drift` audit no longer reports it. "Mark reviewed" (proposal) is a display filter, not a verdict — reviewed items stay listed and visibly marked.
4. Post-audit diff ("new since last run") requires stored audit history — no persistence exists today (gap).

## 5. Filters

Chips for severity (4), category (9 `DriftCategory` values), contract kind, "fabricated only", "hide reviewed"; free-text over `spec_reference`/`message`. Filter state lives in the URL (shareable). Result count announced via `role="status"`.

## 6. States

|| State | Rendering |
|---|---|---|
|| Pre-audit | empty: "Run an audit to populate the canvas" + CTA |
|| Loading | synchronous `POST /v1/drift/audit` → "Auditing…", `aria-busy`, skeleton rows |
|| Clean | "No drift findings — spec and code agree" + verified chip + counts (proof of a real run, not a blank pane) |
|| Findings | severity-sorted list + detail on selection |
|| Partial | index incomplete → steel banner "Partial index — findings may undercount" |
|| Stale | spec edited or HEAD moved since audit → steel overview + re-run CTA |
|| Error | `role="alert"` mapped per `API_REFERENCE` codes: 401 auth, 403 roots, 404 repo, 413 >2MB, 422 payload, 429 retry-after |
|| Permission-denied | 403 → lock + "outside allowed workspace roots" (ADR-010) |

## 7. API → UI mapping

|| Endpoint / command | Surface element |
|---|---|---|
|| `POST /v1/drift/audit` → `DriftReport` | header status, overview strip, findings list, detail |
|| `POST /v1/summarize` → `PMDriftSummary` | narrative panel — lavender when LLM-authored, verified when deterministic template |
|| `attestline fix-prd` → `FixPrdResult` | remediation apply step for citation findings |
|| `POST /v1/webhooks/github` + `attestline-drift` composite action | PR gate surface (`12O-0`); check-run result mirrors this list |
|| `POST /v1/publish` | share report to PR/Linear/Jira |
|| `GET /v1/dashboard` | org-level roll-up link-out |

## 8. Known gaps

|| Item | Designed | Missing |
|---|---|---|
|| Finding persistence | filters/reviewed/diff spec'd | audits are ephemeral — no finding IDs, history, or server-side triage |
|| Structured expected/observed | diff view spec'd | must be parsed from `message`/`remediation` strings today |
|| "New since last audit" | header delta spec'd | needs stored runs |
|| SARIF surface | not drawn | `--sarif` export exists; no viewer/upload path |
|| Reviewed state | filter spec'd | no endpoint — client-only if shipped |

## 9. Accessibility (WCAG 2.2 AA)

- Findings table keeps shipped semantics: `caption`, `scope="col"`, severity badge = icon + text.
- Detail pane opens as a labelled region; Esc returns focus to the row; list ↔ detail arrow-key navigation.
- Severity is never color alone (ramp + icon + label per brand §2); counts in tabular JetBrains Mono.
- Audit-completion announced via `aria-live="polite"`; `prefers-reduced-motion` makes diff reveals and row expansion instant.

## 10. Engineering dependencies & open questions

**Needs from engineering:** finding IDs + audit history for persistence/triage; structured `expected`/`observed` fields on `DriftFinding`; `git_sha`/`indexed_at` on `DriftReport`; partial-index flagging.
**Open:** does "mark reviewed" belong server-side (per-org state) or is audit immutability the feature? Should `12O-0` PR-gate results deep-link into this surface? Category taxonomy — keep 9 values or expose a coarser PM-facing grouping?
