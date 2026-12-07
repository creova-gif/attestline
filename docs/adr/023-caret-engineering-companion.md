# ADR-023: Caret — engineering intelligence companion character system
- **Status:** Proposed
- **Owner:** Justin Mafie

## Context
The Attestline brand kit needed a product-engineering character to accompany the
verification workflows (PRD discovery, indexing, drift audits, citation checks,
release gates). The character must distinguish verified repository evidence from
recommendations and unresolved requirements, must not imply work that isn't
occurring, and must never claim to independently develop software. Six
non-anthropomorphic concepts were designed in the Paper file (page 22 —
Character System): Caret, Lens, Ticker, Anchor, Relay, Ledger.

## Decision
Adopt **Caret** — a single cursor bar with a status dot and evidence chip — as
the compact engineering companion. Rendering is CSS + WAAPI over an inline SVG
master (four locked sizes, PNG sprite fallback); a 14-state deterministic state
machine driven solely by a product event adapter; evidence classes reuse the
kit's semantic tokens (signal/azure/amber/red/lavender/steel). Full standard:
`design/character/caret-character-standard.md`. Engineering implementation is
gated on product-owner approval.

## Alternatives Considered
- **Lens**: strong inspection metaphor but implies a search tool more than a
  status companion; harder to read at 16–24px.
- **Ticker**: honest throughput binding, but visually reads as a progress bar,
  not a companion.
- **Anchor**: clear contract metaphor; too heavy/solemn for an always-on rail.
- **Relay**: good event vocabulary; rings suggest notifications/noise.
- **Ledger**: closest to the PRD surface; document form competes with the PRD
  editor itself.
- **Rive/Lottie/Three.js renderers**: rejected — runtime and bundle cost
  unjustified for a single honest glyph.

## Consequences & Failure Modes
- Positive: near-zero bundle (≤8 KB budget), zero anthropomorphism risk, direct
  brand inheritance from the Attestline name, states that cannot lie.
- Risk: an extremely minimal mark may underwhelm marketing surfaces — mitigated
  by keeping the marketing site illustrations separate from the product
  companion.
- Risk: color-only reading for color-blind users — mitigated by pairing every
  evidence color with shape/text.
- Failure mode to guard: adapter emitting states not backed by real runtime
  events; covered by the eval suite and acceptance criteria.
