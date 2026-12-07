# Attestline — Design System Specification

**Status:** Design proposal — not implemented. System is asset-complete (tokens + Paper kit); **adoption in `ui/` requires engineering approval** (`ATTESTLINE_DISCOVERY.md` §4).
**Source of truth:** `brand/tokens/ATTESTLINE_DESIGN_TOKENS.json` (79 tokens, 3 tiers) → `attestline-tokens.css` (CSS custom-property export). Paper: p-9-0 `8O-0` tokens map, p-7-0 `5T-0` color/type, p-8-0 `CZ-0` icons, p-K-0 `F0-0` a11y.
**Direction:** A — Precision Engineering (system) + B — citation layer (evidence typography). Approved, `ATTESTLINE_CREATIVE_DIRECTIONS.md`.

---

## 1. Foundations — token architecture

Three tiers; semantic tokens never hold raw values, components never reference primitives directly.

| Tier | Role | Examples |
|---|---|---|
| `primitive` | Named raw values | `graphite #101318`, `signal #B9F76B`, `space.4 = 16px`, `radius.md = 4px`, `motion.base = 160ms` |
| `semantic` | Theme-scoped intent | `bg-canvas`, `border-default`, `text-secondary`, `status-drift`, `focus-ring` — resolved per `theme-dark`/`theme-light` |
| `component` | Bound anatomy | `citation-pill`, `status-chip`, `evidence-card`, `alignment-score`, `drift-finding`, `ai-explanation` |

CSS export names: `--pmc-<name>`; theme switch via `[data-theme="dark"|"light"]` on a root element. Dark is the product default (`:root` = dark).

## 2. Color

Dark-first product; light for marketing/docs surfaces.

| Role | Dark | Light |
|---|---|---|
| Canvas | `#101318` graphite | `#F1F5EF` paper |
| Surface / raised | `#20252D` / `#2A3038` | `#FFFFFF` / `#FAFBF8` |
| Border default / strong | paper @ 8% / 16% | ink @ 10% / 20% |
| Text primary / secondary / muted | `#F1F5EF` / `#93A1B5` / `#738399` | `#16181D` / `#5B6470` / `#738399` |
| Accent / on-accent | `#B9F76B` / `#101318` | `#4C7A1F` / `#F1F5EF` |
| Focus ring | `#B9F76B` | `#4C7A1F` |

**Restraint rule:** phosphor (`signal`) is spent on verified states, the caret, and focus rings only — never decoration. Light theme swaps to `signal-deep` for AA contrast; phosphor never sits on paper.

## 3. Semantic status ramp

Always **icon + text** — never color alone (a11y floor + brand rule, p-K-0 `F0-0`).

| Status | Dark | Light | Marker |
|---|---|---|---|
| Verified | `signal #B9F76B` | `signal-deep #4C7A1F` | phosphor tick |
| Aligned | `azure #8AD8F0` | `azure-deep #11698A` | aligned-bars glyph |
| Drift detected | `amber #FFB454` | `amber-deep #8A5410` | delta glyph + 2px left rule |
| Blocking | `red-strong #FF8585` | `red-deep #B3261E` | ✕ chip (`red #FF6B6B` = large/icon only) |
| Unverified | `steel #738399` | `steel #738399` | hollow chip |
| In progress | `lavender #C4B5FD` | `lavender-deep #6D4BD0` | pulse-eligible |
| AI-generated | lavender + label | lavender-deep + label | left-rule container + "Generated — unverified" |

## 4. Grid & layout

- **Base unit:** 4px. Scale: 4 / 8 / 12 / 16 / 24 / 32 / 48 / 64 (`space.1`–`space.16`).
- **Columns:** strict 12-col at 1440 desktop; 8-col at 768 (`ZN-0`); 4-col at 390 (`KV-0`).
- **Borders:** hairline `1px` at `border-default` (8%/10% ink); `border-strong` for emphasis.
- **Elevation:** **zero shadows.** Depth = border + tone shift (`surface` → `raised`) only.
- **Radius:** 0 / 2 / 4 / 6 / pill. Product UI defaults to `md 4px`; citation pills `sm 2px`.
- **Panes:** resizable split panes divide at 4px handles with hairline separators (see registry).

## 5. Typography

| Role | Face | Weights | Rules |
|---|---|---|---|
| Display (marketing) | Space Grotesk | 600 | tight tracking; headline case |
| Editorial accent (B-layer) | Instrument Serif | display only | heroes/pull-quotes on light; **never dense UI** |
| UI headings/body | Inter | 400/500/600 | ~68ch measure on light surfaces |
| Code, evidence, citations, metrics | JetBrains Mono | 400/500 | **tabular figures mandatory** for scores/numbers |

**Scale (proposed, 4px-aligned):** 12 (mono pills/chips) · 13 (secondary) · 14 (body) · 16 (body-large/inputs) · 20 (h3) · 24 (h2) · 32 (h1/product) · 40–56 (marketing display). Line-heights: 1.2 display, 1.4 UI, 1.5 body, 1.6 mono blocks.

**Signature pattern:** citation pill `[1] src/models.py:42` — JetBrains Mono 12px, `sm` radius, hairline border. This is the B-layer footnote made structural.

## 6. Motion

| Token | Value | Use |
|---|---|---|
| `fast` | 100ms | hover, focus rings, chip state flips |
| `base` | 160ms | pane resize settle, expand/collapse, tab switch |
| `slow` | 240ms | overlay/sheet entry, alignment-bars logo animation |
| easing | `cubic-bezier(0.2,0,0,1)` | all transitions; decelerate-in only |

Rules: no spring physics, no parallax, no looping ambient animation (deterministic brand). `prefers-reduced-motion`: all motion → instant. Status changes may use one 100ms color cross-fade — calm, not celebratory.

## 7. Themes

- **Dark (default, product):** graphite canvas. All product screens on p-F-0 assume it.
- **Light (marketing/docs):** paper canvas; `signal-deep`/`azure-deep`/`amber-deep`/`red-deep`/`lavender-deep` swaps; B-layer citation ink `indigo-doc #3B4BD8` available on light only.
- Mixed-theme rule: an embedded verified-evidence block may keep dark canvas inside a light doc page, framed by hairline border — never invert phosphor onto paper.

## 8. Provenance visual system (hard rule)

Verified evidence and generated content **must never share a visual language**:

| Class | Treatment |
|---|---|
| Verified evidence | hairline card, mono citation pill, phosphor tick, `file:line` always shown |
| AI-generated | lavender 2px left-rule container + persistent `Generated — unverified` label; inner citations styled *unresolved* until re-verified |
| Stale evidence | steel/muted + explicit `indexed at <commit>` age label |
| Failed/fabricated | blocking chip + strikethrough on the dead citation |

## 9. Iconography

Geometric, 1.5px stroke, square terminals, 16/20/24px grid (p-8-0 `CZ-0`). Custom glyphs required: `file:line` citation, contract, drift delta, verified-check-in-brackets, aligned-bars, turnstile mark. Status icons double as the non-color channel of the semantic ramp. No filled-icon styles; no emoji in product UI.

## 10. Accessibility floor — WCAG 2.2 AA

- Contrast: text pairs above are pre-verified AA (e.g. `steel-strong` on graphite, `signal-deep` on paper); `steel` reserved for muted/decorative and ≥14px secondary text.
- Status = mark + label + color (triple channel). Focus visible ring = `focus-ring` token, 2px offset.
- Targets ≥24px (AA) / 44px preferred touch; tabular mono for all metrics so score changes don't shift layout.
- `prefers-reduced-motion` honored; keyboard operability across panes/tabs/palette is a shipping gate, matching `web/canvas.py`'s existing AA landmark/skip-nav precedent.

## 11. Divergence register (to reconcile at handoff)

| Surface | Today | System |
|---|---|---|
| `ui/app/globals.css` | light theme, `#1f6feb` accent, ad-hoc | tokens + dark-first |
| `web/canvas.py` | dark, `#0a0a0c`, own palette | tokens (engineering-owned file) |
| Paper file | 79 tokens verified mirroring JSON | aligned |
