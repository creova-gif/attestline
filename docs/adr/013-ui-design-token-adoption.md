# ADR-013: UI design-token adoption (Attestline brand)
- **Status:** Accepted
- **Owner:** Justin Mafie

## Context
The `ui/` Next.js app and the `web/canvas.py` HTML surface each shipped their own
uncoordinated palette: `ui/app/globals.css` used a light GitHub-style scheme
(`#f6f7f9` / `#1f6feb`), while `web/canvas.py` used an ad-hoc dark scheme
(`#0a0a0c` / `#60a5fa` / `#10b981`). Neither matched the approved brand system
defined on the design workstream (`brand/tokens/ATTESTLINE_DESIGN_TOKENS.json`,
mirrored in `docs/design/ATTESTLINE_ENGINEERING_HANDOFF.md` §2–§3).

## Decision
Adopt the `--pmc-*` token system in both surfaces:

- `ui/app/tokens.css` vendors `brand/tokens/attestline-tokens.css` verbatim
  (three-tier tokens: primitives → semantic → component hooks).
- `ui/` ships **dark-first** (graphite `#101318` canvas) as the product default,
  matching the approved flagship direction; the `[data-theme="light"]` token
  block is available for a future preference toggle.
- Brand fonts load via `next/font`: Space Grotesk (display), Inter (UI),
  JetBrains Mono (code/metrics) with system fallbacks.
- The single existing screen is restructured to the L-0 visual language:
  216px nav rail, 44px topbar, hairline borders (`rgba(241,245,239,.08)`),
  no shadows, semantic chips with icon+label, mono citation pills.
- `web/canvas.py` hexes remapped per the handoff §3 table (verified `#B9F76B`,
  drift `#FFB454`, blocking `#FF8585`, unverified `#738399`).

## Alternatives Considered
- Keep `ui/` light-first: rejected — the approved brand direction is dark-first
  product; the light scheme was never reviewed against the token ramp.
- Tailwind migration: rejected for this PR — the app is class-based CSS today;
  token adoption via CSS custom properties is the lowest-risk path and keeps
  the diff reviewable.
- `prefers-color-scheme` auto-theming: deferred — dark is the launch identity;
  a deterministic default avoids environment-dependent renders until a real
  theme preference exists.

## Consequences & Failure Modes
- Severity/status hues change (green `#1a7f37`→phosphor `#B9F76B`, blue
  accent→deep-signal/azure) — visual review required but no behavioral change.
- `next/font` Google fetches occur at build; offline builds would need the
  fallback stacks already declared in the tokens.
- `ui/` contains zero raw hexes except the favicon SVG and the nav-rail
  background (`#0b0e12`) / evidence pane (`#0c0f13`), which are brand values not
  yet exported as tokens — candidates for the next token revision.
- DX invariants hold: no API/route/behavior changes; `--json`/`--sarif` output
  unaffected.
