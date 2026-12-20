# Attestline — Component Registry

**Status:** Design proposal — not implemented. Components verified in Paper: core kit p-A-0 `74-0` (93 nodes), technical kit p-B-0 `8N-0`, trust layer page `PaO` (8 real Paper components `Ca1`–`Ca9`), desktop concepts page `PaP` (proposed). Impl status reflects `ui/` (3 components: `Workspace`, `SpecPane`, `ContractsPane`).
**Legend:** ✅ designed · 🟡 partial/spec-level · ❌ not drawn · impl: I / IU / P / M.
**Token bindings:** semantic tokens from `ATTESTLINE_DESIGN_TOKENS.json`; all states use the status ramp (icon+text, never color alone); all surfaces hairline + zero shadows.

---

## 1. Core components (Paper `74-0`)

| Component | States | Token bindings | Paper | Impl |
|---|---|---|---|---|
| Button — primary | default/hover/active/disabled/loading | `accent` bg, `accent-on-accent` text, `radius.md`, motion.fast | `74-0` | M |
| Button — secondary/ghost | same set | hairline `border-default`, `text-primary` | `74-0` | M |
| Status chip | 7 ramp states | `status-*`, mono 11px uppercase +0.06em, icon+text | `74-0` | P (text chips in `SpecPane`) |
| Citation pill | resolved/unresolved/stale/dead | `citation-pill` comp token: mono 12px, `radius.sm`, hairline | `74-0`/`8N-0` | P (plain `file:line` text) |
| Input — text | default/focus/filled/error/disabled | `bg-surface`, `focus-ring` 2px, `radius.md` | `74-0` | P (repo/PRD path fields) |
| Textarea — spec editor | default/focus | `font-ui` 14px, `bg-canvas` | `74-0` | P (`SpecPane` textarea) |
| Nav rail item | default/hover/active/disabled + badge | `text-secondary`→`text-primary`, active = hairline + signal caret | `74-0` | M (no nav exists) |
| Top bar | default/scrolled | `bg-surface`, hairline bottom | `74-0` | M |
| Card — generic | default/hover/selected | `evidence-card` comp token: hairline, `radius.md`, `bg-surface` | `74-0` | P |
| Table | header/row hover/selected/empty | hairline row rules, mono numeric col | `74-0`/`R3-0` | M |
| Tabs | active/inactive/hover | hairline underline, `accent` active indicator | `74-0` | M |
| Alert / callout | info/verified/drift/blocking | ramp border-left 2px + icon + label | `74-0` | M |
| Toggle | on/off/disabled | `accent` on, `steel` off, motion.fast | `74-0` | M |
| Metric / score display | default/delta | `alignment-score` comp token, tabular mono | `74-0`/`L-0` | P (score strip) |
| Tooltip / popover | — | `bg-raised`, hairline, `radius.md` | `74-0` | M |
| Modal / sheet | open/confirm-destructive | `bg-raised`, scrim 60% graphite | spec-level | M |
| Dropdown / select | open/item states | `bg-raised`, hairline | `74-0` | M |
| Empty state | — | `text-muted` + hairline illustration frame | spec-level | M |
| Skeleton / loading | — | `bg-raised` pulse, motion.slow | spec-level | M |
| Badge / count | — | mono 11px, `bg-raised` | `74-0` | M |
| Breadcrumb | — | `text-secondary`, `/` separators mono | spec-level | M |
| Keyboard shortcut hint | — | mono 11px, hairline kbd box | spec-level | M |

## 2. Technical components (Paper `8N-0` + hi-fi screens)

| Component | States | Token bindings | Paper | Impl |
|---|---|---|---|---|
| Evidence card | verified/stale/failed | hairline, phosphor tick, mono `file:line`, `indexed at <commit>` age label | `8N-0`, `L-0` | P (`ContractsPane` list) |
| Citation pill (footnote) | resolved/unresolved/dead | `citation-pill`; dead = strike-through + blocking chip | `8N-0`, `OZ-0` | P |
| Drift diff | spec↔code field/line diff, severity | `drift-finding`: delta glyph, 2px amber left rule, mono diff lines | `8N-0`, `L-0`/`GC-0` | P (text findings) |
| Score badge (alignment) | 0–100, verified/degraded | `alignment-score` tabular mono, ramp threshold colors | `8N-0`, `L-0` (76/100) | P |
| REQ card (requirement) | verified/drift/blocking/unverified | status ramp, mono `REQ-n` id, citation pills | `L-0`, `R3-0` | M |
| Edge-case checklist | item checked/unchecked/verify-all | checkbox hairline, mono items, generated label on set | `8N-0`, `V8-0` | P (list render) |
| Provenance label | verified/stale/AI | `status-*` + `indexed at <commit>` / `Generated — unverified` | `8N-0` | M |
| AI-content container | default/collapsed | `ai-explanation`: lavender 2px left rule, persistent label, inner citations unresolved | `8N-0`, `L-0` | M |
| Repo selector | connected/disconnected/error | hairline dropdown, repo glyph, org scope | spec-level | P (free-text path) |
| Branch selector | default/open | mono branch name, commit short-sha | spec-level | M |
| Commit selector / pinned SHA | current/stale | mono sha, stale = steel + age label | spec-level | M |
| Severity indicator | info/warning/blocking | ramp chip + delta glyph | `GC-0` | P (severity sort exists) |
| Scope matrix (PRD↔repo coverage) | cell states covered/partial/gap | hairline grid, ramp fills + text, mono row/col heads | `IY-0`/`R4-0` region | M |
| Resizable panes | 2/3-pane, collapsed | 4px handle, hairline separator, motion.base settle | `L-0`, `D0-0` | P (fixed split) |
| Gate checklist row | pass/fail/pending | phosphor tick / blocking ✕ / steel pending | `IY-0` | M |
| Verification history entry | pass/fail/run | mono timestamp, sha, ramp status | spec-level | M |
| Flag status row | on/off/rollout%/stale | ramp chips, mono flag key | ❌ not drawn | M |
| Telemetry event row | verified/missed/extra | ramp chips, mono event name + source | ❌ not drawn | M |
| Command palette | open/item/active | `bg-raised`, mono query, kbd hints | ❌ not drawn | M |
| Notification item | read/unread | ramp dot + text | ❌ not drawn | M |

## 2b. Trust & Verification component layer (page `PaO`, real Paper components)

True reusable Paper components (not hand-built layers) created on page
**13 — Trust & Verification System**. Import via `paper:components/<id>`.
Instance overrides supported on all props.

| Paper ID | Component | Key props | Paper | Impl |
|---|---|---|---|---|
| `Ca1` | AttestCitationPill | `file`, `line`, `status` (resolved/stale) | `PaO` | P (plain `file:line` text in `SpecPane`) |
| `Ca2` | AttestStatusChip | `status` (verified/aligned/drift/blocking/unverified/in-progress/ai), `label` | `PaO` | P (text chips) |
| `Ca3` | AttestEvidenceCard | `title`, `status`, `code`, `citations[]` | `PaO` | P (`ContractsPane` list) |
| `Ca4` | AttestDriftFinding | `finding`, `expected`, `found`, `severity` (drift/blocking), `citation` | `PaO` | P (text findings) |
| `Ca5` | AttestRequirementCard | `reqId`, `title`, `status`, `citations` | `PaO` | M |
| `Ca6` | AttestGateRow | `gate`, `status` (pass/fail/pending), `detail` | `PaO` | M |
| `Ca7` | AttestUnverifiedClaim | `claim`, `source`, `citation` — lavender AI treatment, never verified-green | `PaO` | M |
| `Ca9` | AttestTraceRow | `req`, `impl`, `evidence`, `status` | `PaO` | M |

## 2c. Desktop concept artboards (page `PaP` — proposed surface)

No native/desktop implementation exists (`api/server.py`, `cli`, `ui/` web only).

| Artboard | Content | Paper | Impl |
|---|---|---|---|
| `a861` | Verification command centre — nav rail, drift findings, evidence inspector w/ provenance+history, status bar | `PaP` | M (proposed) |
| `a862` | First-run / local indexing onboarding — steps, progress, contracts discovered | `PaP` | M (proposed) |
| `a89L` | Evidence review mode (alt layout) — drift list + inspector columns | `PaP` | M (proposed) |

## 3. Pattern rules

1. **No new primitives.** Missing component → compose from kit + comp tokens; new tokens go through the tokens JSON first.
2. **Evidence vs generated split is non-negotiable** — no component may render AI output in the verified visual language (registry rows 25–28 enforce).
3. **Metrics are mono tabular.** Prose metrics are a defect.
4. **Every interactive component** ships the state set: default / hover / focus-visible / active / disabled / loading / error — spec-level where not yet drawn (`74-0` covers most).

## 4. Implementation gap summary

| Layer | Designed | Exists in `ui/` |
|---|---|---|
| Core kit (22) | ✅ `74-0` | ~3 partial (chips, inputs, score strip as inline markup) |
| Technical kit (19) | 14 ✅/🟡, 5 ❌ | ~6 partial inside `SpecPane`/`ContractsPane` |
| Next to build | citation pill (true token styling), REQ card, AI container, provenance label, panes handle | — |
