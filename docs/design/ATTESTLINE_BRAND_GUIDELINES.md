# Attestline — Brand Guidelines

**Status:** Approved direction (A+B hybrid) → ready for asset iteration
**Assets:** `brand/logo/svg/`, `brand/icons/`, `brand/tokens/`

---

## 1. The mark

The Attestline symbol is the **turnstile** (⊢): a phosphor caret beside two aligned rules. In formal logic ⊢ means "proves" — the brand literalized: *spec proves code*. The caret is Attestline; the two bars are spec and implementation, aligned.

- **Files:** `brand/logo/svg/attestline-symbol.svg` (dark), `-light.svg`, `-mono.svg` (`currentColor`), `attestline-lockup-horizontal.svg`, `-horizontal-light.svg`, `-lockup-vertical.svg`, `brand/icons/favicon.svg`, `app-icon.svg`.
- **Clear space:** one caret-width (1× mark stem) on all sides.
- **Minimum size:** symbol 16px; horizontal lockup 96px wide. Below 16px use `favicon.svg` (chunkier geometry).
- **Wordmark:** lowercase `attestline` in Space Grotesk 600, −0.3 letter-spacing. Never "Attestline" in lockups; sentence docs may write "Attestline" in prose.
- **Never:** rotate, gradient-fill, add shadows, recolor the caret away from signal-green (or deep-signal on light), place phosphor on light backgrounds (use `-light` variant), or pair with Cursor's (Anysphere) visual language.

## 2. Color

Dark-first product, light marketing/docs. Source of truth: `brand/tokens/ATTESTLINE_DESIGN_TOKENS.json` + `attestline-tokens.css`.

| Role | Dark | Light |
|---|---|---|
| Canvas | `#101318` graphite | `#F1F5EF` paper |
| Surface | `#20252D` | `#FFFFFF` |
| Text primary | `#F1F5EF` | `#16181D` |
| Text secondary | `#93A1B5` | `#5B6470` |
| Accent | `#B9F76B` phosphor | `#4C7A1F` deep signal |
| B-layer citation ink | — | `#3B4BD8` |

**Semantic ramp** (always icon + text, never color alone):

| Status | Dark | Light |
|---|---|---|
| Verified | `#B9F76B` | `#4C7A1F` |
| Aligned | `#8AD8F0` | `#11698A` |
| Drift detected | `#FFB454` | `#8A5410` |
| Blocking | `#FF8585` | `#B3261E` |
| Unverified | `#738399` | `#738399` |
| In progress | `#C4B5FD` | `#6D4BD0` |
| AI-generated | `#C4B5FD` + label | `#6D4BD0` + label |

**Restraint rule:** phosphor is spent on verified states, the caret, and focus rings — never decoration. One accent is the brand's proof of discipline.

## 3. Typography

| Use | Face | Notes |
|---|---|---|
| Marketing headlines | Space Grotesk 600 | tight tracking |
| Editorial display accents | Instrument Serif | B-layer: heroes/pull-quotes only, never dense UI |
| Product headings/UI | Inter 500–600 | |
| Body | Inter 400 | ~68ch measure on light surfaces |
| Code, evidence, citations, metrics | JetBrains Mono | **tabular figures mandatory** for scores/numbers |
| Citation pills `[1] src/x.py:42` | JetBrains Mono 12px | signature B-layer pattern |

All typefaces are OFL — no licensing risk.

## 4. Evidence vs. generated content (hard rule)

Verified evidence and AI output must never share a visual language:

- **Verified evidence:** hairline card, mono citation pill, phosphor tick, `file:line` always shown.
- **AI-generated:** lavender left-rule container + persistent "Generated — unverified" label; citations inside AI content are styled as *unresolved* until re-verified.
- **Stale evidence:** steel/muted + explicit "indexed at <commit>" age label.

## 5. Voice

Precise, declarative, evidence-forward. Claim → citation cadence. No AI hype, no fabricated metrics/testimonials, no "10x." Approved lines: `Spec. Verify. Ship.` · `From product intent to engineering truth.` · `Your PRD should know what your code knows.` · `Product clarity. Engineering evidence. Release confidence.`

## 6. Applications

- **CLI:** `▎ attestline` caret prefix; output uses the same semantic ramp.
- **GitHub org avatar / social:** `app-icon.svg` (graphite field, mark centered).
- **README:** horizontal lockup + `SPEC. VERIFY. SHIP.`; hairline badges only.
- **Docs/light surfaces:** `-light` lockups; phosphor never on paper.

## 7. Open production items

- Outline wordmarks to paths (needs Space Grotesk font + vector tool).
- PNG exports: favicon 16/32/48, touch 180, app 512, social cards — needs a rasterizer.
- Paper/Figma artboards once workspace access is confirmed.
