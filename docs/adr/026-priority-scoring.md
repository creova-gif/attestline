# ADR-026: Priority Scoring — Declared RICE, Honest Missing

## Status

Accepted — M45.

## Context

The directive lists prioritization frameworks as a core module, and the
artifact graph now holds enough requirements/opportunities to rank. The
constraint that shaped the design: **a score computed from missing factors
is fabricated evidence** — the same class of dishonesty the verified-link
system exists to prevent. A PM who never assessed confidence should see
"confidence missing," not a plausible-looking number.

## Decision

`src/attestline/scoring.py` computes **RICE** (`reach × impact × confidence
/ effort`) purely from an artifact's declared `attrs`:

- `reach` — affected users per period (numeric)
- `impact` — RICE discrete scale (numeric, or named
  minimal/low/medium/high/massive → 0.25/0.5/1/2/3)
- `confidence` — percent (>1) or fraction (≤1)
- `effort` — person-weeks (must be > 0)

Missing or unparseable factors make the result `score: null` with a
`missing` list naming exactly what's absent — never silently defaulted.
`verified_links`/`link_count` are reported alongside as an evidence
signal reviewers can weigh; they are **not** folded into the score —
evidence strength and declared confidence are separate axes.

Scoring is **computed on read** (`GET /v1/artifacts/{id}/score`,
`GET /v1/artifacts/scores` leaderboard sorted computable-first-desc, CLI
`artifacts score`/`scores`) — never persisted, so scores can't drift from
the attrs that produced them.

## Consequences

- Any artifact kind can be scored, but unscorable artifacts rank last in
  leaderboards rather than being hidden — gaps are visible, not silently
  filtered.
- Alternative frameworks (WSJF, MoSCoW) fit the same shape — a
  `framework` param is a follow-on once a second framework exists.
