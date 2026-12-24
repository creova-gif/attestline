# ADR-037: Marketing Site — Static HTML, Spec-Honest Claims

## Status

Superseded (2026-12-23) — the marketing surface consolidated into the `ui/`
app's own marketing routes (`ui/app/page.tsx` + `/docs` `/changelog`
`/compare` `/security` `/enterprise`), which the Pages workflow deploys to
`creova-gif.github.io/attestline/`. `site/` was removed to eliminate
parallel-copy drift; this ADR remains as the record of the original decision.

## Context

P4 calls for the marketing site; `ATTESTLINE_MARKETING_WEBSITE.md`
specifies 9 Paper artboards, an install-first CTA strategy, a
claims-traceability rule, and a hard "no trackers" commitment. The
spec recommends Next.js + Tailwind, but also mandates static-first
output and zero third-party trackers.

## Decision

`site/` ships as dependency-free static HTML/CSS/JS — no build step,
no framework, no analytics. Eight pages implement the spec's
page-by-page content contract: hero, features, how-it-works,
pricing, docs, changelog, comparison, FAQ (the install/footer
artboard is covered by the shared footer + install blocks on every
page).

Honesty constraints honored from the spec:

- Claims trace to `ATTESTLINE_DISCOVERY.md` §2 — shipped vs
  engine-shipped/UI-planned statuses are labeled per card.
- Pricing shows "Planned — spec pricing $29–49/PM/mo, not yet
  available" with a waitlist path; no fake checkout.
- The terminal card is labeled "actual output … your numbers will
  differ" and uses real command shapes.
- Footer states the only third-party request is the Google Fonts CDN
  (OFL fonts); zero ad-tech, cookies, or analytics.

Tokens come from `brand/tokens/attestline-tokens.css` verbatim.

## Consequences

- The site can be served by any static host (GitHub Pages, S3,
  nginx) with zero infrastructure.
- A Next.js rebuild remains possible later; the content contract is
  page-level, not framework-level.
- Docs/changelog pages link into the repo rather than duplicating
  content that would drift.
