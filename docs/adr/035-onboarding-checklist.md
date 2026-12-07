# ADR-035: Onboarding Checklist — Funnel Progress Computed From State

## Status

Accepted — M54.

## Context

P4 calls for an onboarding funnel. The verification-engine funnel
(journeys 1–4 in `ATTESTLINE_USER_JOURNEYS.md`) needs live repo-cache
state that does not persist; the *artifact-layer* funnel — the moat
loop a new org actually walks — is fully computable from the durable
artifact store. A checklist that reports progress it cannot verify
would violate the product's core rule.

## Decision

`src/attestline/onboarding.py` `compute_onboarding` reads the org's
artifacts once and evaluates nine funnel steps, each satisfied only
by real stored state:

feedback ingested → requirement created → evidence linked →
evidence verified (`verified_at` stamp) → prioritized (computable
RICE) → roadmap planned → release scoped → decision logged →
handed off (`attrs.handoff.status == "dispatched"`).

Every done step reports the satisfying `artifact_id` as `detail` —
the checklist doubles as a tour of the org's real graph.
`next_step`/`next_command` name the first gap and its copy-paste
remedy.

`GET /v1/onboarding` + `attestline onboard [--json]` expose it;
standard artifact auth and org-key scoping apply.

## Consequences

- Progress is *evidence*, not a wizard flag — deleting the artifact
  that satisfied a step un-completes it.
- The funnel order mirrors the moat loop, so "what do I do next" is
  always the cheapest remaining edge in the traceability chain.
- Steps needing external systems (a live Keelway dispatch, a real
  repo-index verification) can only complete through the real
  command — the checklist cannot be gamed by writing attrs by hand
  except where the stamp itself is the honest record (e.g. a
  fabricated `verified_at` would still require store write access,
  same trust boundary as every other artifact field).
