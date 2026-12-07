# Attestline — Paper Workspace

**File:** [Attestline — Brand Identity & Product Design](https://app.paper.design/file/01M8HJJWGKT3FYKC2JRK24V5VK)
**Team:** CREOVA → Projects folder
**Status:** Audited — see `ATTESTLINE_PAPER_AUDIT.md` + `ATTESTLINE_DESIGN_COMPLETION_MATRIX.md` (90 verified artboards, 22 pages; all 53 brief screens drawn — 53/53 designed). Doc set complete per brief §38.

## Structure (22 pages, per brief §16)
00 Cover · 01 Product Strategy · 02 Brand Research · 03 Creative Directions ·
04 Brand Identity · 05 Logo System · 06 Color & Typography · 07 Iconography ·
08 Design Tokens · 09 Core Components · 10 Technical Components ·
11 Application Shell · 12 User Journeys · 13 Wireframes ·
14 High-Fidelity Screens · 15 Prototypes · 16 Marketing Website ·
17 Docs & DX · 18 Social & Launch · 19 Accessibility · 20 Engineering Handoff ·
21 Archived Explorations

## Built — full kit, all 22 pages populated
- **Design tokens:** 79 tokens in-file — mirrors `brand/tokens/ATTESTLINE_DESIGN_TOKENS.json`.
- **00 Cover** · **01 Product Strategy** (category/promise/position, naming risk)
- **02 Brand Research** (competitor landscape + white space) · **03 Creative
  Directions** (A adopted, B grafted, C retired) · **04 Brand Identity**
  (turnstile rationale, tagline, voice, AI-content rule)
- **05 Logo System** (3 variants + usage rules + construction grid +
  app-icon/favicon previews) ·
  **06 Color & Typography** (palette + semantic ramp + 4-font type scale)
- **07 Iconography** (glyph set) · **08 Design Tokens** (3-tier token map +
  delivery) · **09 Core Components** (buttons, chips, inputs, nav, cards,
  citation pills w/ specs + tabs, alerts, toggle, metric numerals) ·
  **10 Technical Components** (evidence card, diff,
  AI note treatment, provenance states, score badge)
- **11 Application Shell** (anatomy diagram + responsive) · **12 User Journeys**
  (4 flows) · **13 Wireframes** (4 lo-fi frames)
- **11 Mobile shell 390** — collapsed rail, spec cards, evidence bottom-sheet
- **14 Hi-fi screens (52)** — Living PRD (dark + light), Evidence Inspector, Drift Findings,
  Release Readiness, Onboarding steps 1+2+3, Requirements table,
  Release Notes (verified claims + lavender generated narrative),
  Edge Cases (generated checklist w/ verify-all flow), PR Check,
  Contract Explorer, Citation Repair, Flag Verification, Telemetry
  Verification, Multi-Repo Alignment, Workspace Dashboard, Release
  Gate Checklist, Scope Coverage, Verification History & Export,
  PRD Import, GitHub App Install, Integrations Hub, Command Palette,
  Org & Security, Offboarding, Welcome, Indexing, Global Search,
  Notifications, Repo Dashboard, Contract Comparison, ADR Explorer,
  Plugin Install, MCP Config, Preferences — full map in
  `ATTESTLINE_SCREEN_INVENTORY.md`
- **15 Prototypes**
  (links to in-repo HTML prototypes + live CLI)
- **16 Marketing (5)** — hero (nav, headline, install CTA, terminal card) +
  Features section (3 features + AI-honesty block) + Install/Footer
  (command block, trust signals, footer) + Docs page (nav, sidebar IA,
  install/audit terminal, On-this-page rail) + Changelog (entries cite
  [REQ-n] + PR#) ·
  **17 Docs & DX** · **18 Social & Launch** (social card, README spec,
  launch copy) · **19 Accessibility** (contrast ratios, state=mark+color,
  mechanics) · **20 Engineering Handoff** (assets, priorities, invariants) ·
  **21 Archive** (Direction C)

- **02 Research** — appended measured Wappalyzer findings (24-site peer
  scan, `~/Downloads/build-fw/tech/wappalyzer_*.csv`): Next.js+Tailwind
  dominant (17/24), Radix/shadcn/Base UI component layer, PostHog/Vercel
  Analytics in dev-tool set vs ad-tech (Pixel/LinkedIn/Google Ads) on
  Cognition/Devin/LangChain, Sanity CMS x4, Lucide near-universal.
  Implications: build marketing on Next.js+Tailwind; "no trackers" is a
  real differentiator; restraint vs GSAP/Three.js-heavy peers.

## Conventions
- SVG marks are native Paper vector nodes (editable, not flattened).
- Layer names via `layer-name` attributes; sections named `NN / Title`.
- Fonts: Space Grotesk, Inter, JetBrains Mono, Instrument Serif (all verified
  available in the file).
