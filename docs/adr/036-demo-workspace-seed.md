# ADR-036: Demo Workspace Seed — A Real Chain, Not a Mock

## Status

Accepted — M55.

## Context

P4 calls for a demo workspace. A demo that fabricates verified
stamps or stages fake handoffs would be self-refuting for a product
whose pitch is *verifiable claims*. The seed must produce state a
user could have produced themselves — and `attestline onboard` (M54)
should be able to verify it.

## Decision

`src/attestline/demo.py` `seed_demo_workspace` populates an org with a
coherent nine-artifact chain — two verbatim `source` feedback items,
`insight`, `opportunity`, a RICE-scored `requirement`,
`roadmap_item` (horizon `now`), `release`, `experiment`, and
`decision`.

Honesty constraints:

- `artifact` links are stamped `verified_at` only through
  `verify_evidence_link` — the target's existence is the verified
  claim, and it is true.
- `contract`/`telemetry` links are added only when the caller passes
  a real `repo_map` + `repo_root` (`--repo-root` indexes the repo);
  otherwise omitted rather than faked.
- Keelway handoff is never attempted — dispatch is a real side
  effect. The seeded org therefore reports 8/9 onboarding steps,
  which is itself the demo: the checklist shows exactly what a real
  org still owes.

Idempotency: every artifact carries `attrs.demo_seed`; a second run
reports `already_seeded` and writes nothing.

`attestline demo [--org-id demo] [--repo-root .] [--json]` exposes it;
no API endpoint — seeding is a local/operator action.

## Consequences

- `attestline demo && attestline onboard` is a five-second product tour
  computed entirely from stored state.
- The demo doubles as a fixture for the E2E journey test's shape —
  same entities, same link semantics.
- A hand-crafted `verified_at` would still require store write
  access; the trust boundary is unchanged.
