# Attestline — Accessibility Spec (WCAG 2.2 AA)

**Status:** Spec — Paper p-K-0 `F0-0` verified; contrast ratios below **computed** from `brand/tokens/ATTESTLINE_DESIGN_TOKENS.json` hexes (WCAG relative-luminance formula)
**Partial impl:** `web/canvas.py` ships landmarks, skip-link, `:focus-visible` rings, live filter announcements; `ui/` ships `.sr-only` + skip-link.

---

## 1. Contrast — dark theme (on graphite `#101318` unless noted)

| Pair | Ratio | Verdict |
|---|---|---|
| paper text `#F1F5EF` | 16.88:1 | ✅ AAA |
| paper on slate `#20252D` | 13.97:1 | ✅ AAA |
| steel-strong secondary `#93A1B5` | 7.10:1 | ✅ AAA |
| steel-muted `#738399` | 4.82:1 | ✅ AA normal |
| signal verified `#B9F76B` | 14.69:1 | ✅ AAA |
| azure aligned `#8AD8F0` | 11.66:1 | ✅ AAA |
| amber drift `#FFB454` | 10.55:1 | ✅ AAA |
| red-strong blocking `#FF8585` | 7.93:1 | ✅ AAA |
| red `#FF6B6B` (icons/large only) | 6.71:1 | ✅ AA — **not for small text; red-strong is the text token** |
| lavender AI `#C4B5FD` | 10.08:1 | ✅ AAA |
| graphite text on signal buttons | 14.69:1 | ✅ AAA |

**Dark theme: all tokens pass AA; the only rule is red `#FF6B6B` reserved for ≥18pt/icons, text uses `#FF8585`.**

## 2. Contrast — light theme (on paper `#F1F5EF` / white)

| Pair | Ratio | Verdict |
|---|---|---|
| ink `#16181D` | 16.11:1 (17.76 on white) | ✅ AAA |
| ink-secondary `#5B6470` | 5.44:1 | ✅ AA |
| steel muted `#738399` | **3.50:1** | ⚠️ **AA-large only — banned below 18px/14px-bold on light** |
| signal-deep verified `#4C7A1F` | 4.63:1 | ✅ AA (tight — no AAA claim) |
| azure-deep aligned `#11698A` | 5.58:1 | ✅ AA |
| amber-deep drift `#8A5410` | 5.68:1 | ✅ AA |
| red-deep blocking `#B3261E` | 5.93:1 | ✅ AA |
| lavender-deep AI `#6D4BD0` | 5.34:1 | ✅ AA |
| indigo-doc citations `#3B4BD8` | 5.98:1 | ✅ AA |
| paper text on signal-deep buttons | 4.63:1 | ✅ AA |

**Action item:** `steel` as `text-muted` on light fails small-text AA — either raise to `ink-secondary` below 18px or add a `--text-muted-strong` token. Flagged for token revision; currently documented-but-violable.

## 3. Never-color-alone (hard rule, SC 1.4.1)

- Every status = **icon/glyph + text label + color.** Status chips carry `VERIFIED`/`DRIFT`/`BLOCKING` text in mono uppercase — tokens enforce this.
- Diff lines: `+`/`-` glyphs, not red/green fill alone.
- AI-generated content: lavender **container** + persistent `Generated — unverified` text label — lavender alone is never the signal (brand guidelines §4).
- Citation states (resolved/unresolved/stale) get distinct text labels, not just ink color.

## 4. Keyboard & focus (2.1.x, 2.4.x)

| Requirement | Spec |
|---|---|
| Focus visible | 2px `focus-ring` (signal/signal-deep) offset ring — 14.69:1 and 4.63:1 vs canvas; never removed |
| Skip links | "Skip to workspace" — shipped in `web/canvas.py` + `ui/` |
| Focus order | visual order; findings table roving `tabindex`, arrow-key row nav |
| Focus not obscured (2.4.11/2.4.12, new in 2.2) | sticky headers must not cover focused rows — `scroll-margin` required |
| No keyboard trap | panes/dialogs: Esc closes, focus returns to trigger |
| Dragging (2.5.7) | any split-pane resizer needs keyboard equivalent (`←/→` on separator) |

## 5. Screen reader

- Audit results announce via `aria-live="polite"` ("N findings, score 76/100") — shipped in canvas filter announcements; required in Next.js rebuild.
- Citation pill `[1] src/models.py:42` → `aria-label="Citation 1: src slash models dot py line 42, verified"` — filename + line + verification state in the name.
- Findings table: `<table>` semantics or `role=grid`; severity announced as text, icon `aria-hidden`.
- Score badge: `role="img"` + `aria-label="Alignment score 76 out of 100"`.
- AI blocks: region labeled `Generated — unverified` so SR users can't mistake it for evidence.

## 6. Motion (2.3.x, prefers-reduced-motion)

- Token ramp 100/160/240ms max — within vestibular-safe bounds.
- `prefers-reduced-motion`: all transitions → instant; the alignment-bars logo animation renders static (aligned state). **Not yet implemented anywhere — required in token CSS.**

## 7. Forms & errors

- Inputs: visible label (never placeholder-only); errors via `aria-describedby` + `role="alert"` on submit.
- Error text uses `red-deep`/`red-strong` + icon + text ("repo path not found") — never red border alone.
- Repo path field: `spellcheck=false`, mono font — `file:line` content is code.

## 8. Targets & mobile (2.5.8)

- Minimum 24×24 CSS px all targets; **44px preferred** on the 390 shell (`KV-0`).
- Citation pills in dense tables get ≥24px row hit areas; exception (inline) does not apply inside action rows.
- Bottom-sheet evidence pane on mobile: sheet handle is a button, not a gesture-only affordance.

## 9. Implementation gap table

| Surface | Status |
|---|---|
| `web/canvas.py` | Landmarks + skip + focus rings shipped; **palette is off-brand (`#0a0a0c`) and unmeasured vs AA — reconcile at handoff** |
| `ui/` (globals.css) | `.sr-only` + skip-link shipped; ad-hoc palette, severity colors unverified vs tokens; no reduced-motion |
| Marketing artboards | Spec-level pass pending build; `steel` light-theme violation above |
| Live-regions/keyboard nav in `ui/` | Not implemented — required for findings table |

**Verdict:** palette verified AA at spec level (one flagged pair); mechanics are spec-complete, implementation-partial. No item blocks brand approval; `steel`-on-light and reduced-motion block "implemented AA" claims.
