# ADR-028: Release Readiness — Evidence Verdicts, Not Checklists

## Status

Accepted — M47.

## Context

The `release` artifact kind existed but had no semantics: a release was
a label, not a gate. The directive calls for release readiness reviews
where every in-scope requirement's evidence state is visible — and the
moat is precisely that evidence state is *verifiable*, not asserted.

## Decision

`src/attestline/readiness.py` computes a `ReadinessReport` on read:

- **Scope** — `artifact`-kind links on the scoping artifact that resolve
  to `requirement` artifacts in the same org. Missing or non-requirement
  targets are skipped; a release linking nothing reports `no_scope`.
- **Per requirement** — every evidence link is re-validated with M46's
  `check_link_freshness`, so the report reflects *current* state. Status:
  - `ready` — ≥1 `verified` link and zero `stale`
  - `at_risk` — any `stale`, or links exist but none verified
    (inferred/unverifiable/unknown-only)
  - `no_evidence` — zero links at all
- **Verdict** — `ready` / `at_risk` / `not_ready` (any `no_evidence`) /
  `no_scope`.
- **Score** — each requirement's RICE score and `missing_factors` ride
  along; evidence strength and declared priority stay separate axes.

Surfaces: `GET /v1/artifacts/{id}/readiness?repo_root=` (org-scoped,
workspace-root boundary) and `attestline artifacts readiness`. `repo_root`
is optional but recommended — without it contract/telemetry freshness
reports `unknown`, which conservatively counts toward `at_risk` rather
than silently assuming the stamp still holds.

## Consequences

- Readiness is computed, never stored — it can't drift from the evidence
  it summarizes.
- The conservative `unknown → at_risk` rule means callers wanting a
  clean bill should pass `repo_root`; the report's per-status counts make
  the reason visible either way.
- Any artifact kind can be a scope (not just `release`) — roadmap items
  or opportunities get the same verdict for free.
