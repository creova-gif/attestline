# ADR-033: E2E Journey — The Release-Gate Proof

## Status

Accepted — M52.

## Context

`docs/product/PRODUCT_REQUIREMENTS.md` §6 defines the commercial-beta
gate: "one E2E journey (feedback→requirement→verified contract→
handoff→release) passes." Every hop shipped as its own milestone with
its own tests, but nothing proved the *chain* — a regression could
break the seam between two green modules and no gate would notice.

## Decision

`tests/test_e2e_journey.py` runs the full journey deterministically,
parametrized over both artifact store backends (file + sqlite):

1. `parse_feedback` ingest → `source` artifacts (same shape the API
   ingest endpoint writes)
2. `source → insight → opportunity → requirement` via verified
   `artifact` links
3. `contract` (`path:line`) + `telemetry` (event name) links verified
   against a real `RepoMap` + tmp repo root
4. `score_artifact` RICE + `check_link_freshness` per-link verdicts
5. `compute_experiment` — honestly reports `unbound` when the declared
   flag has no call site (gate semantics, not a failure of the journey)
6. `release` artifact scoped to the requirement → `compute_readiness`
   verdict `ready`
7. `handoff_requirement` → fake gateway returns a result →
   `dispatched`, `attrs.handoff` stamped, task payload carries the
   evidence snapshot
8. `decision_log` + `supersede_decision` — current vs historical split
9. `draft_prd` — deterministic PRD citing the graph with verified marks

A second test asserts the boundary: a `source` artifact cannot be
handed off (kind gate).

## Consequences

- The release-gate criterion is now a CI-enforced test, not a claim.
- The journey doubles as executable documentation of the moat loop —
  reading it top-to-bottom is reading the product.
- Store-backend parity is exercised across the *whole* chain, not just
  CRUD.
