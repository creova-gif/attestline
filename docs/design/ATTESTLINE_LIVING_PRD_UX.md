# Attestline — Living PRD UX Specification

**Status:** Design proposal — partially implemented. Shipped today: a single Next.js screen (`ui/components/Workspace.tsx`, `SpecPane.tsx`, `ContractsPane.tsx`) wired to 3 API endpoints, plus the static `web/canvas.py` HTML render. Everything beyond that — navigation, REQ chips, resizable panes, provenance editing, commit context — is **not implemented**.
**Depends on:** `ATTESTLINE_DISCOVERY.md`, `ATTESTLINE_BRAND_GUIDELINES.md`, `ATTESTLINE_PAPER_AUDIT.md`, `ATTESTLINE_DESIGN_COMPLETION_MATRIX.md`, `ui/README.md`, `docs/API_REFERENCE.md`
**Paper:** artboard `L-0` on p-F-0 (flagship, verified); shell anatomy `D0-0` (1440), `ZN-0` (768), `KV-0` (390) on p-C-0; edge cases `V8-0`.

---

## 1. Purpose

The Living PRD is Attestline's flagship surface: the spec document stays in continuous dialogue with indexed repository contracts. The product promise is *spec proves code* (⊢) — every claim in the spec is either verified against `file:line` evidence or visibly marked otherwise.

## 2. Anatomy (per `L-0`)

Three-pane workspace inside the app shell:

|| Pane | Width | Contents |
|---|---|---|---|
|| Nav rail | 64px icons / 240px expanded | Workspace + repo selector, surfaces (Living PRD, Drift Findings, Evidence, Release Readiness), branch/commit context block at bottom |
|| Spec pane (center) | flexible, min 480px | Alignment score strip; PRD rendered as sections with REQ status cards; edge-case checklist block; markdown source editor |
|| Evidence pane (right) | 360–480px | Evidence cards for the selected REQ (see `ATTESTLINE_EVIDENCE_INSPECTOR_UX.md`), drift diff, generated-content cards |

**Pane mechanics (proposal):** draggable splitters, min widths enforced, double-click resets, widths persisted per workspace. Splitters are focusable (`role="separator"`, `aria-orientation`) and arrow-key adjustable in 24px steps (Shift = 96px).

## 3. REQ status chips

Each requirement block (heading or `REQ-*` token) carries a chip derived from linked findings:

|| Chip | Rule | Ramp |
|---|---|---|---|
|| Verified | every cited contract matched in last audit | phosphor `#B9F76B` + tick icon |
|| Drift | ≥1 non-critical finding linked | amber `#FFB454` + delta icon |
|| Blocking | ≥1 critical finding or fabricated citation | red `#FF8585` + stop icon |
|| Unverified | not yet audited / no citations checked | steel `#738399` + hollow icon |
|| Generated | content is AI-produced, unverified | lavender `#C4B5FD` + "Generated — unverified" label |

Chips are icon + text, never color alone (brand §2 hard rule). The engine has no requirement model today — chips derive from `DriftFinding.spec_reference` only (gap, §7).

## 4. Alignment score semantics

The score strip (top of spec pane) shows `overall_score`, `deterministic_score`, `workflow_score`, and always the denominator: `matched_contracts / total_spec_contracts`. Numbers use JetBrains Mono tabular figures.

- **Denominator:** the score measures *declared* spec↔contract matches only. Code that no spec references is invisible to it.
- **Freshness:** render "audited `<time>` · index `<commit>`". If the spec text or repo HEAD changed since the run, downgrade to steel + "stale — re-run audit".
- **What it does NOT prove** (required info affordance): not test coverage, not runtime correctness, not a release gate by itself. `workflow_score` reflects only structural sections (`has_acceptance_cards`, `has_rollback_section`, `has_out_of_scope_section`, `has_adr_references`).

## 5. Editing provenance

- **User-authored:** default styling; edits invalidate prior audit results ("edited since audit" staleness marker on the score strip).
- **AI-suggested edits** (`fix-prd` proposals, `summarize` output): lavender left-rule container + persistent "Generated — unverified"; per-change Accept / Reject; citations inside AI content render as *unresolved* until a fresh audit verifies them.
- **Hard rule:** never silently modify the spec. `fix-prd` defaults to `--dry-run`; `applied` stays `false` until explicit user approval (flow spec'd in `ATTESTLINE_EVIDENCE_INSPECTOR_UX.md` §4).
- **ADR references:** `ADR-00n` citations in the spec deep-link to the ADR contract in the explorer; unindexed refs surface as `unindexed_adr` findings.
- **Commit/branch context:** header shows repo root, PRD path, branch, short SHA, index timestamp. `RepoMap`/`DriftReport` carry no git fields today (gap).

## 6. States

|| State | Rendering |
|---|---|---|
|| Default | three panes, last audit results, fresh evidence styling |
|| Loading | audit runs synchronously via `POST /v1/drift/audit` — button → "Auditing…", pane skeletons, `aria-busy` |
|| Empty (pre-audit) | "Run an audit to populate the canvas" (shipped copy); evidence pane shows index-only contracts |
|| Clean audit | "No drift findings — spec and code agree" + verified chip + counts (proof the audit ran, not blank space) |
|| Partial | index incomplete → steel banner "Index partial — N files skipped" (needs API field) |
|| Stale | spec edited or HEAD moved since audit → all verdict chips to steel + re-run CTA |
|| Error | `role="alert"` banner; map 401/403/404/413/422/429 per `API_REFERENCE` §error codes |
|| Permission-denied | 403 workspace-roots → lock icon + "outside allowed roots — contact admin" (ADR-010) |
|| Responsive | `ZN-0` 768: evidence pane collapses to tab; `KV-0` 390: single-column stacked panes |

## 7. API → UI mapping

|| Endpoint / command | Surface element |
|---|---|---|
|| `POST /v1/index` | evidence-pane contract lists, nav counts, index freshness |
|| `POST /v1/drift/audit` | score strip, REQ chips, findings feed, status chip (`DONE`/`DONE_WITH_CONCERNS`/`BLOCKED`/`NEEDS_CONTEXT`) |
|| `POST /v1/checklist` | edge-case checklist block (P0/P1/P2 groups, citation pills, scenario + expected behavior) |
|| `attestline fix-prd --dry-run` → `FixPrdResult` | AI-suggested spec edits (proposed, never applied) |
|| `POST /v1/summarize` | optional PM narrative card — lavender "Generated — unverified" when LLM-authored |
|| `GET /v1/dashboard` | nav-level org roll-up (proposal) |
|| `GET /readyz` | index warm state in nav |

## 8. Known gaps

|| Item | Designed | Missing |
|---|---|---|---|
|| Citation-repair flow | spec'd in Evidence Inspector §4 — original → proposed correction → evidence inspection → user approval; never silently modifies specs | `/v1/fix-prd` + RepairView shipped (M59) at whole-document granularity; per-item accept/reject + Paper drawing still missing |
|| REQ model | chips spec'd | no requirement entity in engine; derived from `spec_reference` only |
|| Branch/commit context | header block spec'd | no `git_sha`/`branch` fields on `RepoMap`/`DriftReport` |
|| Markdown rendering | doc view + editor spec'd | shipped as raw `<textarea>` only |
|| Multi-doc PRDs, revision history | not designed | no persistence layer at all |

## 9. Accessibility (WCAG 2.2 AA)

- Contrast ≥4.5:1 text, ≥3:1 UI chrome on graphite/paper tokens; phosphor ring `:focus-visible` (2px, never phosphor decoration elsewhere).
- Keyboard: skip-link to workspace (shipped), splitter resize, REQ list arrow navigation, checklist `<details>` native semantics (shipped pattern).
- Status = icon + label + `aria-live="polite"` announcements for audit completion; findings in a `<table>` with `caption` and `scope` (shipped pattern).
- `prefers-reduced-motion`: pane transitions and diff highlights become instant; no parallax, ever.

## 10. Engineering dependencies & open questions

**Needs from engineering:** `/v1/fix-prd` endpoint; `git_sha`/`branch`/`indexed_at` on `RepoMap`; skipped-file reporting; code-excerpt endpoint for evidence cards.
**Open:** spec pane = markdown editor or rendered-doc view (or both)? Requirement IDs — authored tokens (`REQ-1`) or auto-derived from headings? Team SaaS: real-time co-editing and version history, or git-as-history?
