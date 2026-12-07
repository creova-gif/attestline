# Attestline — Creative Directions

**Status:** Approved — A+B hybrid (A system, B citation layer)
**Scope:** All three directions defined; **A and B developed further** per brief preference. C retained as a documented alternate.

---

## Direction A — Precision Engineering

**Tagline register:** `SPEC. VERIFY. SHIP.`
**One-line:** The brand as a calibration instrument — everything measured, nothing decorative.

### Rationale
Attestline's credibility claim is *zero fabricated citations*. The identity should look like the thing it ships: deterministic output, audited numbers, exact coordinates. A precision-engineering brand signals to technical buyers that the product's rigor is cultural, not cosmetic. It also differentiates hard against Cursor's soft purple gradients and against AI-brand slop (glowing orbs, neural spaghetti).

### Visual system

- **Palette (dark-first):** Graphite `#101318` bg · Slate `#20252D` surface · Steel `#738399` secondary text · Paper `#F1F5EF` light surface · Ink `#16181D` text on light.
- **Signal accent:** `#B9F76B` (phosphor green) — used *only* for verified/positive states and active cursor indicators. Restraint is the brand: one accent, high contrast, never decorative.
- **Semantic ramp:** Verified `#B9F76B` · Aligned `#8AD8F0` · Drift `#FFB454` · Blocking `#FF6B6B` · Unverified `#738399` · In-progress `#C4B5FD` (always paired with icon + label — never color alone).
- **Typography:** Headings — **Geist** or **Space Grotesk** (OFL); body/labels — **Inter**; code/evidence — **JetBrains Mono** or **Geist Mono**. Numbers/metrics always tabular-figure mono.
- **Grid:** 4px base unit, strict 12-col technical grid, hairline borders (`1px`, 8% ink), zero shadows — elevation via border + tone shift only.
- **Iconography:** geometric, 1.5px stroke, square terminals, 16/20/24px grid. Custom glyphs needed: `file:line` citation, contract, drift delta, verified-check-in-brackets.
- **Graphic language:** ASCII-adjacent technical annotation — `[verified]`, `src/models.py:42`, coordinate labels, leader lines, spec-sheet captions. Diagrams look like instrumentation, not illustration.

### Logo concepts (A)

1. **Caret + bracket** — a text caret `|` seated inside square brackets `[ ]`, reading as "the cursor inside the contract." Wordmark: lowercase `attestline` in Space Grotesk/Geist, tracking −2%.
2. **Alignment mark** — two offset horizontal rules (spec / code) that snap into one when aligned. States: aligned = single bar + caret; drifted = split bars. The logo literally demonstrates the product.
3. **Caret-delta** — caret + delta triangle drift glyph for drift surfaces only (secondary mark).

**Recommendation:** concept 2 — it *is* the product thesis, works at 16px (favicon: split-bar glyph), animates naturally (bars snap together), and is unambiguous at mono.

### Applications
- **Marketing site:** black graphite canvas, mono spec-sheet captions, live drift-audit demo as hero (a real `attestline drift` output, not a mock). Headline: `Spec. Verify. Ship.`
- **Product:** dark-first UI; evidence pane uses mono typography + file:line pills; verified = phosphor tick.
- **GitHub:** README header = aligned-bars glyph + `SPEC. VERIFY. SHIP.`; badges stay hairline-outline.
- **CLI:** `▎attestline` caret prefix; success output in phosphor, drift in amber — matching semantic ramp.

### Risk check
Could read as *too* austere for nontechnical founders; mitigate with Direction B's editorial warmth on marketing surfaces (hybrid option below).

---

## Direction B — Product Intelligence

**Tagline register:** `INTENT MEETS EVIDENCE.`
**One-line:** Editorial clarity — the product spec treated like a document of record.

### Rationale
If the buyer is the Head of Product or founder (not the engineer), the brand should feel like a premium product-intelligence instrument — closer to Linear's polish or a Bloomberg-terminal-for-product than to a dev tool. Editorial typography signals "document authority," which maps onto the Living PRD: the spec as the canonical record, continuously notarized by code.

### Visual system

- **Palette (light-first):** Paper `#F7F6F2` canvas · Ink `#1A1C1E` text · Warm slate `#5B6470` · Deep indigo `#3B4BD8` (or `#2E45C8`) as primary accent — a "document ink," not a neon. Verified uses a quiet green `#2E9E62`; drift amber `#C78029`; blocking `#D64545`.
- **Typography:** Headlines — a serif or editorial grotesk: **Instrument Serif** (display accents only), **Source Serif 4**, or **Fraunces** (OFL); interface — **Inter** or **Söhne-like** grotesk fallback; code — **JetBrains Mono**. Serif is reserved for product-intent surfaces; code stays mono — the pairing *performs* intent-meets-evidence.
- **Layout:** generous margins, editorial measure (~68ch), card-based information hierarchy, subtle 2–4px radii, soft 1px borders, restrained elevation.
- **Iconography:** 1.5px rounded caps, slightly friendlier geometry than A; same glyph semantics.
- **Graphic language:** margin notes, footnote citations (`[1] src/models.py:42`), pull-quote evidence blocks, "document of record" framing — the PRD rendered like a legal instrument with exhibits.

### Logo concepts (B)

1. **The notarial caret** — a fine serif caret/asterisk ※-like mark combining a cursor caret with a footnote dagger — "every claim footnoted."
2. **Margin-note mark** — a document rectangle with a margin annotation that *also* forms a caret; reads instantly as "annotated spec."
3. **I/E ligature** — Intent ∩ Evidence overlap glyph in the wordmark (subtle, could read generic).

**Recommendation:** concept 2 — literal but distinctive, degrades gracefully at small sizes, and the margin-note motif translates directly into the product's citation UX.

### Applications
- **Marketing site:** light paper canvas, editorial headline `Your PRD should know what your code knows.` Serif display for chapters, mono for every cited file. Feels like reading a beautifully typeset technical report.
- **Product:** same surfaces as A but light theme primary; evidence citations styled as footnote calls — visually distinct from AI prose (which uses a clearly-labeled "Generated" style).
- **Social:** document-scan aesthetic — PRD excerpts with margin annotations as share cards.

### Risk check
Serif display can tip into generic "premium SaaS." Guardrail: serif only for display/short lines; all dense product UI remains grotesk — never let the editorial voice reduce legibility.

---

## Direction C — Living Systems (alternate, undeveloped)

**Register:** `CONTINUOUS ALIGNMENT.` Node-graph identity: requirements and contracts as connected nodes, drift as broken edges, verification as reconnected links. Motion-first, diagram-native.

**Verdict:** most visually distinctive, but highest risk — node-graph branding is the most overused AI-startup trope of 2024–25, and motion-heavy identity fights the product's "deterministic, not vibes" thesis. Recommend retiring unless A/B both fail review. Its one salvaged idea — **the alignment diagram motif** (spec bar ↔ code bar) — is already folded into Direction A's logo.

---

## Hybrid recommendation (for approval)

**Adopt A as the system, borrow B's citation typography.**

- Direction A's palette, grid, and restrained signal color as the product + identity system.
- Direction B's **footnote/margin-note citation treatment** as the signature UI pattern — it makes verified evidence visually *structural*, not just colored.
- Marketing site runs dark (A) for the hero/product story; docs and long-form can run light.

This satisfies both audiences without maintaining two brands: engineering rigor in the product, editorial legibility in the evidence layer.

## Decision matrix

| Criterion | A — Precision | B — Editorial | C — Living |
|---|---|---|---|
| Differentiation | High | Medium | Low (trope) |
| Fits verification thesis | Excellent | Good | Poor |
| Technical buyer trust | Excellent | Good | Medium |
| Nontechnical approachability | Fair | Excellent | Good |
| Accessibility headroom | High (restraint) | Medium | Low (motion) |
| Small-scale legibility | Excellent | Good | Poor |
| **Recommendation** | **Primary** | **Citation layer** | Retire |

## Next steps on approval

1. Winner → `ATTESTLINE_LOGO_SYSTEM.md` + SVG asset set (`brand/logo/`).
2. Palette → `ATTESTLINE_DESIGN_TOKENS.json` (primitive → semantic → component).
3. Type + tokens → `ATTESTLINE_BRAND_GUIDELINES.md`.
4. Both directions preserved here; loser archived under `21 — Archived Explorations` in the Paper structure.
