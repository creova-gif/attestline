# Attestline marketing site

Static site implementing `docs/design/ATTESTLINE_MARKETING_WEBSITE.md`
(9 Paper artboards; install/footer pattern covers the 9th).

- No build step, no dependencies, no trackers — serve `site/` with any
  static host (`python3 -m http.server`, GitHub Pages, nginx, S3).
- Tokens: `brand/tokens/attestline-tokens.css` (duplicated as CSS vars in
  `assets/site.css` — keep in sync if tokens change).
- Claims rule: every capability statement traces to
  `docs/design/ATTESTLINE_DISCOVERY.md` §2 or is labeled planned.
