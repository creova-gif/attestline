# ADR-034: Roadmap View — Horizon-Grouped Items Bound to Releases

## Status

Accepted — M53.

## Context

The `roadmap_item` artifact kind existed since M41 but had no
semantics: items were indistinguishable blobs in the artifact list.
A roadmap is the artifact-graph's *ordering* surface — the question
"what ships when, and what evidence backs it" had no answer.

## Decision

`src/attestline/roadmap.py` `compute_roadmap` projects an org's
`roadmap_item` artifacts into a `RoadmapView` on read:

- **Horizon** — `attrs.horizon` normalized to `now`/`next`/`later`;
  missing or unrecognized values report `unscheduled` rather than
  guessing a bucket.
- **Release binding** — the first `artifact` link resolving to a
  `release`-kind target supplies `release_id`/`release_title`; the
  item's position in a release is visible without a join on the client.
- **Requirement resolution** — `artifact` links resolving to
  `requirement` targets list id + title in link order; non-requirement
  targets (sources, insights) are ignored, dangling refs skipped.
- **Score** — RICE from the item's own attrs via `score_artifact`;
  incomplete factor sets report `score: null` + `missing_factors`,
  the same honesty rule as M45. `link_count`/`verified_links` ride
  along as evidence-strength context.
- **Ordering** — horizon order (now → next → later → unscheduled),
  then descending score (unscored last), then title. Deterministic.

`GET /v1/roadmap` (`product`/`org_id` filters, standard artifact auth)
and `attestline roadmap [--product] [--json]` expose the view. Both
backends (file/SQLite/Postgres) work through the shared
`ArtifactStore` protocol; `product=""` maps to `None` so empty means
"all products", matching the `decision_log`/`draft_prd` convention.

## Consequences

- The roadmap is a *projection*, not a new entity — no schema change,
  no stored ordering to drift out of sync with links and attrs.
- Tenancy is inherited: the view only ever reads the caller's org,
  and org keys bound to their org ignore a requested `org_id`.
- Release readiness (M47) and the roadmap now compose: a release's
  requirements and the items bound to it are one hop apart in the
  same store.
