# Attestline — Engineering Handoff

**Status:** Spec — Paper p-L-0 `F1-0` + this document; **nothing is wired beyond the existing 3-endpoint UI**
**Boundaries (from `ATTESTLINE_DISCOVERY.md` §4):** design owns `docs/design/**` + `brand/**`. **`ui/`, `api/`, `web/canvas.py`, `src/` need a reviewed proposal PR** — this document is that proposal's content.

---

## 1. Artboard → component → endpoint → journey

| Paper artboard | Surface | Component (existing/new) | Endpoint / data source | Journey |
|---|---|---|---|---|
| `KT-0`,`R2-0` | Onboarding 1–3 | OnboardingSteps (new) | `POST /v1/index` | Connect repo → index → first audit |
| `L-0` Living PRD | Flagship workspace | `Workspace.tsx` + `SpecPane.tsx` + `ContractsPane.tsx` (exist); EvidencePane, CitationPill, ScoreBadge (new) | `/v1/index`, `/v1/drift/audit`, `/v1/checklist` | Living-PRD daily loop |
| `GC-0` Drift Findings | Findings triage | FindingsTable (exists, restyle) | `DriftReport` via `/v1/drift/audit` | Triage drift → fix |
| `OZ-0` Evidence Inspector | Citation detail | EvidenceCard, ProvenanceChip (new) | `RepoMap` via `/v1/index` | Verify a claim |
| `R3-0` Requirements | Req table | RequirementsTable (new) | PRD parse — **needs endpoint or client parser** (gap, see §4) | Track requirement state |
| `IY-0` Release Readiness | Gate/coverage | GatePanel, CoverageMatrix (new) | `GET /v1/dashboard`, `POST /v1/release-notes` | Pre-release check |
| `R4-0` Release Notes | Notes + AI narrative | ReleaseNotesView + AI-label container (new) | `/v1/release-notes`, `/v1/summarize` | Publish release |
| `V8-0` Edge Cases | Checklist | ChecklistPane (partial — `<details>` in SpecPane) | `/v1/checklist` | QA pass |
| `12O-0` PR Check — Drift Gate | PR gate | none in-app — **GitHub check-run surface** | GitHub App automation (M21/M22); optional `POST /v1/publish` | PR review gate |
| p-H-0 ×9 | Marketing site | New Next.js app (see `ATTESTLINE_MARKETING_WEBSITE.md`) | none (static) | Acquire → install |
| p-J-0 ×4 | Social/README | Raster assets only | — | Launch |

**Endpoint coverage today:** UI calls exactly `/v1/index`, `/v1/drift/audit`, `/v1/checklist` (of ~24 `/v1/*` routes). The screens above mostly map to *already-shipped* endpoints — the gap is UI, not API.

## 2. Token adoption plan — `ui/app/globals.css`

| Current var | Value | → Token | Value |
|---|---|---|---|
| `--bg` | `#f6f7f9` | `bg-canvas` (light) | `#F1F5EF` |
| `--surface` | `#ffffff` | `bg-surface` | `#FFFFFF` |
| `--border` | `#d9dee4` | `border-default` | `rgba(22,24,29,.10)` |
| `--text` | `#1c2330` | `text-primary` | `#16181D` |
| `--muted` | `#5b6572` | `text-secondary` | `#5B6470` |
| `--accent` | `#1f6feb` | `accent` | `#4C7A1F` |
| `--sev-critical/high` | `#b62324`/`#d1242f` | `status-blocking` | `#B3261E` |
| `--sev-medium` | `#bf8700` | `status-drift` | `#8A5410` |
| `--sev-low` | `#57606a` | `status-unverified` | `#738399` |
| `--ok` | `#1a7f37` | `status-verified` | `#4C7A1F` |

**Decision needed:** `ui/` is light-first today; brand is dark-first. Proposal: ship dark as default (brand flagship) with light via `prefers-color-scheme` — requires engineering sign-off before CSS lands.

## 3. Palette reconciliation — `web/canvas.py`

| Current | → Token | Note |
|---|---|---|
| `#0a0a0c` bg | `#101318` graphite | near-identical, cosmetic |
| `#121216`/`#18181f`/`#272730` | `#20252D`/`#2A3038` slate | surface tiers |
| `#f4f4f6` / `#9494a0` / `#525263` | `#F1F5EF`/`#93A1B5`/`#738399` | text ramp |
| `#60a5fa` | `#8AD8F0` azure | aligned |
| `#10b981` | `#B9F76B` signal | verified — *hue shifts green→phosphor* |
| `#f59e0b`/`#eab308` | `#FFB454` amber | drift |
| `#ef4444` | `#FF8585` red-strong | blocking text |

Delivery: replace hexes with a `--pmc-*` var block mirroring `brand/tokens/attestline-tokens.css` (as `living-prd.html` already does).

## 4. API fields needed for designed screens (engineering asks)

| Screen | Ask |
|---|---|
| `R3-0` Requirements | Requirement-parse endpoint or emit reqs in `DriftReport` — currently implied, not a first-class response |
| `L-0` provenance states | "Indexed at <commit>" timestamp already in `RepoMap`? — verify; else add |
| `IY-0` gate | `/v1/dashboard` exists; confirm it carries gate-level verdicts, else extend |
| All | Stale-evidence flag per citation — design needs it, schema needs a field |

## 5. Asset delivery

**SVG (done, `brand/`):** `attestline-symbol.svg`, `-light`, `-mono` · `attestline-lockup-horizontal.svg`, `-light`, `-lockup-vertical` · `favicon.svg`, `app-icon.svg`.
**PNG (pending rasterizer):** favicon 16/32/48 · touch-icon 180 · app-icon 512 · social card 1200×630 (`ZM-0`) · README banner 1280×320 (`128-0`) · square 1080 (`156-0`).
**Fonts:** Space Grotesk, Inter, JetBrains Mono, Instrument Serif — all OFL, self-host via `next/font`.

## 6. Acceptance criteria per surface

| Surface | Gate |
|---|---|
| `ui/` token PR | 0 raw hexes remain; contrast table in `ATTESTLINE_ACCESSIBILITY.md` holds; dark+light render |
| Living PRD screen | Verified/AI/stale provenance visually distinct per guidelines §4; citation pill mono 12px; score tabular |
| Marketing build | Forbidden-claims checklist passes; install block copies real commands; no trackers |
| README/social | Assets match `128-0`/`ZM-0` specs; coverage badge still truthful |
| CLI skin | `--json`/`--sarif` byte-identical before/after (DX invariants) |

## 7. Sequencing proposal

1. Token PR into `ui/` + `web/canvas.py` (lowest risk, unblocks all screens).
2. `L-0`/`GC-0` restyle on existing components (3 endpoints already wired).
3. `IY-0`/`R4-0`/`V8-0` using existing `/v1/dashboard`, `/v1/release-notes`, `/v1/checklist`.
4. Requirements endpoint (§4) then `R3-0`/`OZ-0`.
5. Marketing app + social assets; onboarding last (needs org/auth surfaces that don't exist yet).

**Design does not merge to `main` paths above without engineering review.** Reviewer: engineering workstream owner for `ui/`, `api/`.
