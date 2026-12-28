---
name: Attestline
description: Every claim about your product, cited to a file and a line.
colors:
  graphite: "#101318"
  slate: "#20252D"
  slate-raised: "#2A3038"
  steel: "#738399"
  steel-strong: "#93A1B5"
  paper: "#F1F5EF"
  ink: "#16181D"
  signal: "#B9F76B"
  signal-deep: "#4C7A1F"
  azure: "#8AD8F0"
  azure-deep: "#11698A"
  amber: "#FFB454"
  amber-deep: "#8A5410"
  red: "#FF6B6B"
  red-strong: "#FF8585"
  red-deep: "#B3261E"
  lavender: "#C4B5FD"
  lavender-deep: "#6D4BD0"
typography:
  hero:
    fontFamily: "'Space Grotesk', 'Geist', sans-serif"
    fontSize: "64px"
    fontWeight: 500
    lineHeight: 1.04
    letterSpacing: "-0.02em"
  view-title:
    fontFamily: "'Space Grotesk', 'Geist', sans-serif"
    fontSize: "22px"
    fontWeight: 500
  body:
    fontFamily: "Inter, system-ui, sans-serif"
    fontSize: "14px"
    fontWeight: 400
    lineHeight: 1.55
  label:
    fontFamily: "'JetBrains Mono', 'Geist Mono', monospace"
    fontSize: "10.5px"
    fontWeight: 400
    letterSpacing: "0.14em"
  code:
    fontFamily: "'JetBrains Mono', 'Geist Mono', monospace"
    fontSize: "13px"
rounded:
  sm: "2px"
  md: "4px"
  lg: "6px"
  pill: "999px"
spacing:
  s1: "4px"
  s2: "8px"
  s3: "12px"
  s4: "16px"
  s6: "24px"
  s8: "32px"
  s12: "48px"
  s16: "64px"
components:
  button-signal:
    backgroundColor: "{colors.signal}"
    textColor: "{colors.graphite}"
    rounded: "{rounded.md}"
    padding: "10px 20px"
    typography: "label-weight medium"
  button-ghost:
    backgroundColor: "transparent"
    textColor: "{colors.paper}"
    rounded: "{rounded.md}"
  card-surface:
    backgroundColor: "{colors.slate}"
    rounded: "{rounded.md}"
    padding: "20px 24px"
  chip-mono:
    backgroundColor: "transparent"
    textColor: "{colors.steel-strong}"
    rounded: "{rounded.sm}"
    typography: "{typography.label}"
---

## Overview

Attestline is a verification instrument, and the design reads like one:
graphite-dark instrument panels, mono-spaced data, status color that carries
verdicts — never decoration. Product default is dark; the marketing surface is
dark-only by brand direction. A full light theme exists for future docs/print
surfaces via `[data-theme="light"]` token overrides.

Source of truth: `brand/tokens/ATTESTLINE_DESIGN_TOKENS.json` → exported to
`ui/app/tokens.css` as `--pmc-*` custom properties. Marketing surfaces use the
`mk-*` class layer; the workspace uses semantic `var(--pmc-*)` tokens directly.
Both themes ship in `tokens.css`; never hardcode a raw hex in a component when
a semantic token exists.

## Colors

- **Canvas/surfaces (dark):** `graphite` canvas → `slate` surface →
  `slate-raised` raised. Depth comes from surface steps and hairlines, not
  shadows.
- **Text roles:** `paper` primary · `steel-strong` secondary · `steel` muted.
  Muted marketing text floors at `paper @ 0.6` opacity — never below WCAG AA.
- **Accent:** `signal` (#B9F76B) is the brand accent — sparing: primary CTAs,
  selection, the one figure that matters. `graphite` text sits on signal.
- **Status palette** is semantic, not decorative: `signal` verified · `azure`
  aligned · `amber` drift · `red-strong` blocking · `steel` unverified ·
  `lavender` in-progress / AI-generated-unverified (the honest-labeling
  signature).
- **Light theme:** `paper` canvas → white surfaces, `ink` text, `signal-deep`
  accent, deep status variants for AA contrast.

## Typography

- **Space Grotesk** — display and view titles, weight 500, tight tracking on
  heroes. Never 700+.
- **Inter** — UI body, 13–14px.
- **JetBrains Mono** — code, data, labels. The `label` role (10.5px, 0.14em
  tracking, uppercase) is the instrument-panel micro-label — used for section
  markers, table heads, status keys.
- **Instrument Serif** — editorial accents only (rare, marketing pull lines).
- Sentence case for all UI text except the mono `label` role.

## Layout

- 4px spacing base; 24–32px page margins, 16px sidebar density, 20–24px card
  padding.
- Workspace: fixed left nav (grouped AGENT / WORKSPACE / VERIFY / DATA /
  SYSTEM), content column ~1100px, `ver-head` view headers for verify surfaces.
- Marketing: asymmetric hero split, alternating text/terminal sections,
  3-column pricing, left-sidebar docs layout.
- Responsive: 1100px collapses workspace grids to stacked (`align-items:
  stretch` mandatory — see `70e968c`); nav → bottom sheets/drawer patterns;
  marketing nav → `Menu` disclosure.

## Elevation & Depth

- Depth = surface steps (graphite → slate → raised) + 1px hairlines
  (`paper @ 6–16%` on dark, `ink @ 10–20%` on light). No drop shadows on
  chrome; no glows, no glassmorphism.
- Focus: `signal` ring (dark) / `signal-deep` (light), 2px, never removed.

## Shapes

- Small radii only: `sm 2px` chips/inline, `md 4px` cards/buttons, `lg 6px`
  panels. `pill` reserved for status dots and keycaps.
- No rounded-everything pills on buttons/cards; squared edges read as
  instrument chrome.

## Components

- **Buttons:** `button-signal` primary (signal bg, graphite text);
  ghost/outline secondary. Marketing hero CTA = `mk-btn-signal`.
- **Terminal cards:** mono 12–13px, `term-dim` comments, prompt in muted,
  status glyphs `✓ ~ ✗` in status palette — the hero signature.
- **Status chips:** quiet mono label + status color; the `GENERATED —
  UNVERIFIED` lavender callout is mandatory treatment for all AI-drafted
  content.
- **Tables/lists:** hairline row rules, right-aligned figures, mono values.
- **Empty states:** honest "not configured / run an audit" copy — never fake
  data.

## Do's and Don'ts

- Do keep one accent; do keep lavender exclusively for unverified AI output.
- Do cite `file:line` styling in mono wherever evidence appears.
- Don't add glows, gradient text, hue gradients on surfaces, or emoji icons.
- Don't place text below AA contrast (muted floor: paper@0.6 on dark).
- Don't fake populated states; empty is a first-class designed state.
