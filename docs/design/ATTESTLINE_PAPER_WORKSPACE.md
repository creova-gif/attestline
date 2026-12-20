# Attestline — Paper Workspace

**File:** [Attestline — Brand Identity & Product Design](https://app.paper.design/file/01M8HJJWGKT3FYKC2JRK24V5VK)
**Team:** CREOVA → Projects folder
**Status:** Audited — see `ATTESTLINE_PAPER_AUDIT.md` + `ATTESTLINE_DESIGN_COMPLETION_MATRIX.md` (90 verified artboards in the original 22-page kit; all 53 brief screens drawn — 53/53 designed). Since expanded to 30 pages: trust-component layer (13), proposed desktop/mobile surfaces (23–24), creative labs (25–27), and asset collections (28–30). Doc set complete per brief §38.

## Structure (30 pages, per brief §16 + trust layer + proposed surfaces + labs + asset collections)
00 Cover · 01 Product Strategy · 02 Brand Research · 03 Creative Directions ·
04 Brand Identity · 05 Logo System · 06 Color & Typography · 07 Iconography ·
08 Design Tokens · 09 Core Components · 10 Technical Components ·
11 Application Shell · 12 User Journeys · 13 Trust & Verification System ·
14 High-Fidelity Screens · 15 Prototypes · 16 Marketing Website ·
17 Docs & DX · 18 Social & Launch · 19 Accessibility · 20 Engineering Handoff ·
21 Archived Explorations · 22 Character System (Caret) ·
23 Desktop Application (Proposed) · 24 Mobile Companion (Proposed) ·
25 Pattern Laboratory · 26 Motion Design System ·
27 Material & Texture Laboratory · 28 Stickers & Collectibles ·
29 Wallpaper Collection · 30 Events Toolkit

- **13 Trust & Verification** (`PaO`) — first true reusable Paper component
  layer: `Ca1`–`Ca9` (citation pill, status chip, evidence card, drift
  finding, requirement card, gate row, unverified-claim block, trace row) +
  3 spec artboards (status/citation grammar, evidence & findings,
  traceability matrix + release gates).
- **23 Desktop Application (Proposed)** (`PaP`) — proposed surface, no
  native impl: verification command centre (`a861`), first-run/local
  indexing (`a862`), evidence review alt layout (`a89L`). All carry
  `PROPOSED — desktop concept` labels per feature-honesty rule.
- **24 Mobile Companion (Proposed)** (`PaQ`) — read-oriented mobile
  surfaces: activity feed w/ blocking-drift alert + evidence cards
  (`a8BS`), release readiness w/ AttestGateRow gate list + biometric-
  gated approval (`a8BT`). `PROPOSED` tags in status bars.
- **25 Pattern Laboratory** (`PaR`) — 18 editable pattern masters:
  turnstile field, citation brackets, verification matrix, branch
  lattice, diff register, coordinate field, evidence chain, commit hash
  field, indentation map, registration marks, footnote cascade,
  dependency weave, precision ruler, requirement lattice, status ramp,
  scan lines, alignment bridges, dot matrix (`a8EH` contact sheet).
- **26 Motion Design System** (`PaS`) — timing tokens (durations,
  easings, rules) + 12 spec'd sequence storyboards w/ impl notes:
  S01 indexing sweep, S02 drift reveal, S03 gate transition, S04
  citation resolve, S05 diff reveal, S06 dependency expand, S07 PR
  check flip, S08 repair preview, S09 turnstile construct, S10 stale
  fade, S11 offline/reconnect, S12 spec→code align (`a8JA`).
  Storyboards honestly labelled — Paper can't render animation;
  production notes give engineering exact timing.
- **27 Material & Texture Laboratory** (`PaT`) — 15 material masters
  w/ production specs: drafting paper, graphite, brushed aluminium,
  vellum, thermal receipt, embossed black, dot-matrix print, blueprint,
  clear acrylic, perforated paper, micro-engraving, archival paper,
  laser-cut geometry, fine grain, engineering pad (`a8M0`).
- **28 Stickers & Collectibles** (`PaU`) — 30 die-cut sticker masters:
  verification glyphs, Caret expressions, engineering humour, technical
  seals; white keyline = die-cut path (`a963`).
- **29 Wallpaper Collection** (`PaV`) — 7 masters: 4 desktop 2560×1440,
  2 mobile 390×844, 1 ultrawide 3440×1440 (`a99Y`).
- **30 Events Toolkit** (`PaW`) — badge (4×3in), thermal-style ticket,
  pull-up banner, 16:9 stage slide, 4:3 check-in kiosk (`a9C9`).
- **22 Character System** (`p-N-0`) — Caret now covers 24 states:
  14 generic runtime (existing matrix `7I9`) + 10 Attestline-specific
  on new supplement `a8NF` (INDEXING, SEARCHING, COMPARING,
  EVIDENCE_FOUND, DRIFT_DETECTED, MISSING_EVIDENCE, STALE_EVIDENCE,
  SPEC_REPAIR_DRAFT, CELEBRATING, DOCS_ASSIST).
- **18 Social & Launch** (`p-J-0`) — extended with `a9EU`: shields-style
  README badges, dev.to blog cover, X post card, launch email header,
  docs OG card (5 more masters).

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
