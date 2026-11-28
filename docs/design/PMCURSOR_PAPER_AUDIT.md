# PMCursor — Paper Workspace Audit

**File:** [PMCursor — Brand Identity & Product Design](https://app.paper.design/file/01M8HJJWGKT3FYKC2JRK24V5VK)
**Audit date:** 2026 (verified via Paper MCP `get_basic_info` per page + spot screenshots)
**Auditor:** design workstream, `design/brand-identity-and-product-system`
**Method:** Every page was read programmatically — artboard IDs, names, and dimensions below are verbatim from the file. Four artboards were screenshot-inspected for quality (Brand Identity, Living PRD, Technical Components, Engineering Handoff).

**Verdict: the workspace is real and substantially complete — 46 editable artboards across all 22 pages.** The user's 100% checklist is accurate as *design coverage*. It is not software readiness: the shipped Next.js UI remains a single screen wired to 3 of ~24 API endpoints (see `PMCURSOR_DISCOVERY.md` §2).

---

## 1. Verified design inventory

| Page | Artboards | Content | Classification |
|---|---|---|---|
| p-1-0 · 00 Project Cover | 1 (`1-0` 1440×900) | Cover / file index | Complete |
| p-2-0 · 01 Product Strategy | 1 (`B9-0` 1440×720) | Category, promise, positioning, naming risk | Complete |
| p-3-0 · 02 Brand Research | 1 (`BA-0` 1440×1200) | Competitor landscape, Wappalyzer findings, white space | Complete |
| p-4-0 · 03 Creative Directions | 1 (`BB-0` 1440×720) | A/B/C comparison; A adopted + B grafted, C retired | Complete — approved |
| p-5-0 · 04 Brand Identity | 1 (`BC-0` 1440×720) | Turnstile mark rationale, tagline, voice, AI-content rule | Complete — approved. *Lower ~55% of frame empty (cosmetic).* |
| p-6-0 · 05 Logo System | 1 (`4K-0` 1440×900, 67 nodes) | 3 variants + usage rules + construction grid + app-icon/favicon | Complete — editable native vectors |
| p-7-0 · 06 Color & Typography | 1 (`5T-0` 1440×1100) | Palette + semantic ramp + 4-font type scale | Complete |
| p-8-0 · 07 Iconography | 1 (`CZ-0` 1440×620) | Glyph set | Complete |
| p-9-0 · 08 Design Tokens | 1 (`8O-0` 1440×820) | 3-tier token map (79 file tokens — verified) | Complete; mirrors `brand/tokens/` |
| p-A-0 · 09 Core Components | 1 (`74-0` 1440×800, 93 nodes) | Buttons, chips, inputs, nav, cards, citation pills, tabs, alerts, toggle, metrics | Complete |
| p-B-0 · 10 Technical Components | 1 (`8N-0` 1440×760) | Evidence card, drift diff, AI-content treatment, provenance states, score badge | Complete. *Lower half empty (cosmetic).* |
| p-C-0 · 11 Application Shell | 3 (`D0-0` 1440, `ZN-0` 768 tablet, `KV-0` 390 mobile) | Shell anatomy + responsive layouts | Complete |
| p-D-0 · 12 User Journeys | 1 (`D1-0` 1440×620) | 4 flows | Complete (spec-level) |
| p-E-0 · 13 Lo-Fi Wireframes | 1 (`D2-0` 1440×720) | 4 wireframes | Complete |
| p-F-0 · 14 Hi-Fi Product Screens | **10** — see §2 | Flagship product surfaces | Complete — highest fidelity in file (601 nodes) |
| p-G-0 · 15 Prototypes | 2 (`EY-0` flow map, `13P-0`) | Links to in-repo HTML prototypes + CLI | Complete (references) |
| p-H-0 · 16 Marketing Website | **9** (`8P-0` Hero, `KU-0` Features, `15H-0` How It Works, `ZO-0` Pricing, `OY-0` Install & Footer, `X0-0` Docs, `X1-0` Changelog, `16C-0` Comparison, `16D-0` FAQ) | Marketing site pages | Complete |
| p-I-0 · 17 Docs & DX | 1 (`EZ-0` 1440×620) | Docs IA, CLI/MCP/plugin surface | Complete (spec-level) |
| p-J-0 · 18 Social & Launch | 4 (`8Q-0` spec sheet, `ZM-0` social card 1200×630, `128-0` README header 1280×320, `156-0` square 1080) | Rendered launch assets | Complete |
| p-K-0 · 19 Accessibility | 1 (`F0-0` 1440×640) | Contrast ratios, state = mark+color, mechanics | Complete (spec-level) |
| p-L-0 · 20 Engineering Handoff | 1 (`F1-0` 1440×680) | Assets, priorities, invariants, branch | Complete — sparse/textual |
| p-M-0 · 21 Archived | 2 (`F2-0` thumbnail 1440×420, `ZP-0` full 1440×900) | Direction C exploration | Archived — possible redundant pair |

**Total: 46 artboards · 22 pages · ~1,600 nodes.** Fonts in file: Space Grotesk, Inter, JetBrains Mono, Instrument Serif (all confirmed present).

## 2. Page 14 — hi-fi screens (the product core)

| ID | Screen | Notes |
|---|---|---|
| `L-0` | Living PRD workspace | Three-pane: nav rail / spec doc with REQ status cards + API surface / Evidence pane with drift diff, lavender GENERATED—UNVERIFIED AI card, checklist; 76/100 alignment score + Run audit CTA. **Shippable fidelity.** |
| `GC-0` | Drift Findings | Findings list + severity |
| `IY-0` | Release Readiness | Gate/coverage surface |
| `KT-0`, `R2-0` | Onboarding steps 1–3 | Connect repo → index → first audit |
| `OZ-0` | Evidence Inspector | Citation/evidence detail |
| `R3-0` | Requirements | Requirements table |
| `R4-0` | Release Notes | Verified claims + generated narrative (labeled) |
| `V8-0` | Edge Cases | Generated checklist + verify-all |
| `12O-0` | PR Check — Drift Gate | PR automation surface |

## 3. Quality observations (screenshot spot-checks)

- **Living PRD (L-0):** production-grade; provenance model visibly enforced (green verified / amber drift / red blocking / lavender AI). This is the flagship and it carries the differentiation.
- **Brand Identity (BC-0):** polished; turnstile mark + phosphor on graphite reads distinctive, non-Linear, non-Cursor.
- **Technical Components (8N-0):** consistent language with product screens.
- **Engineering Handoff (F1-0):** functional but minimal; large empty regions.
- **Recurring cosmetic issue:** several spec-sheet artboards (BC-0, 8N-0, F1-0, others) leave ~40–55% of frame empty. Non-blocking; a fill-to-content pass would tighten the file.

### Corrections applied during audit

- **Hero CTA (artboard `8P-0`, node `AF-0`):** `npm i -g pmcursor` → `pip install pmcursor`. PMCursor is a Python package (`pip install 'pmcursor[server]'` per README); npm install would not work. Before: npm CTA. After: pip CTA.
- **Install block (artboard `OY-0`, node `P4-0`):** `npm i -g pmcursor && pmcursor audit` → `pip install pmcursor && pmcursor audit`. Same factual fix.
- Docs page (`X0-0`/`Y8-0`) already read `pip install pmcursor` — correct, untouched.

## 4. Coverage gaps vs. brief §29 screen inventory

The brief lists 53 screens. Paper covers the flagship set (§2) + shells + marketing. **Not present as screens** (documented only or absent): workspace/project/repository dashboards, global search, command palette, notifications, PRD-import flow detail, citation-repair flow, contract comparison, ADR explorer, feature-flag verification, telemetry verification, multi-repo alignment, release gate checklist detail, scope coverage, verification history, report export, integration detail screens (GitHub App install, Linear, Jira, MCP config), org/admin settings, security & privacy, preferences, billing.

Verdict: **designed core is strong; breadth screens remain the honest backlog.** They should be built on the shipped component kit rather than invented ad hoc.

## 5. Consistency with the repo

- Token set in-file (79 tokens) mirrors `brand/tokens/PMCURSOR_DESIGN_TOKENS.json` — verified.
- Product screens reflect real capabilities (drift findings, citations, score) and correctly label unimplemented surfaces.
- **Divergence to reconcile at handoff:** the repo ships two uncoordinated palettes — `ui/app/globals.css` (light, `#1f6feb` accent) and `web/canvas.py` (dark, `#0a0a0c`). Neither matches the approved brand. Adoption requires engineering approval (see `PMCURSOR_DISCOVERY.md` §4).

## 6. Recommended next actions

1. **Preserve everything** — no artboards need replacement; Direction A+B is approved and internally consistent.
2. Tidy pass: merge/rename the two Direction-C archive artboards on p-M-0; tighten empty spec-sheet frames (set height to content).
3. Build the §4 missing screens on the existing kit when prioritized — biggest UX gaps: citation-repair flow, flag/telemetry verification, release gate detail, integration connection states.
4. Do not restyle `ui/` or `web/canvas.py` without a reviewed proposal PR (engineering workstream boundary).
